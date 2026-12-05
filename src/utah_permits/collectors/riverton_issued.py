from __future__ import annotations

import hashlib
import re
from calendar import month_name, monthrange
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from io import BytesIO
from urllib.parse import urljoin, urlsplit

import pdfplumber
import requests
from bs4 import BeautifulSoup
from openpyxl import load_workbook

from ..models import Permit
from ..public_contract import mountain_date
from .base import CollectionResult, new_session


SOURCE_KIND = "riverton_monthly_issued_register"
_MONTHS = {name.lower(): number for number, name in enumerate(month_name) if name}
_FILENAME = re.compile(r"building-permit-report-([a-z]+)-(20\d{2})\.(xlsx|pdf)(?:\.xlsx)?$", re.I)
_NUMBER = re.compile(r"\d{4,10}")
_DATE = r"\d{1,2}/\d{1,2}/20\d{2}"
_ID_ROW = re.compile(rf"^(\d{{4,10}})\s+(?:({_DATE}))?")
_DATE_ROW = re.compile(rf"^({_DATE})")
_WITH_ID = ("Permit #", "Issue Date", "Project Description", "", "Site Address", "Primary Contractor", "Subdivision", "Status", "Valuation")
_WITHOUT_ID = ("Issue Date", "Project Description", "Site Address", "", "Primary Contractor", "Subdivision", "Status", "Valuation", "Sq. Ft.", "Parcel #")


def _text(value: object) -> str:
    return "" if value is None else " ".join(str(value).split())


def _value(value: object) -> Decimal | None:
    return None if value is None or value == "" else Decimal(str(value))


def _from_pdf_date(value: str) -> date:
    return datetime.strptime(value, "%m/%d/%Y").date()


@dataclass(frozen=True)
class RegisterRow:
    number: str
    issued: date | None
    group: str
    description: str
    address: str
    contractor: str
    subdivision: str
    status: str
    valuation: Decimal | None
    square_feet: Decimal | None = None
    parcel: str = ""

    @property
    def fingerprint(self) -> tuple:
        return (
            self.issued, self.group.casefold(), self.description.casefold(), self.address.casefold(),
            self.contractor.casefold(), self.subdivision.casefold(), self.status.casefold(), self.valuation,
        )

    @property
    def new_building_category(self) -> str | None:
        description = self.description.lower()
        if self.group == "Building-SFR Permit" and re.fullmatch(
            r"(?:new )?(?:sfr|single[- ]family (?:home|dwelling|residence))", description,
        ):
            return "SINGLE_FAMILY"
        if self.group == "Building-MFR Permit" and re.fullmatch(
            r"(?:new )?\d+[- ]plex townhomes?", description,
        ):
            return "MULTIFAMILY"
        return None


@dataclass(frozen=True)
class MonthlyRegister:
    period: date
    rows: list[RegisterRow]
    pdf_url: str
    spreadsheet_url: str
    pdf_hash: str
    spreadsheet_hash: str
    pdf_row_pages: dict[tuple[str, str, date | None], int]

    def evidence(self, row: RegisterRow) -> dict[str, str]:
        page = self.pdf_row_pages.get((row.group, row.number, row.issued))
        pdf = f"{self.pdf_url}#page={page}" if page else self.pdf_url
        return {
            "report_month": self.period.strftime("%Y-%m"), "pdf_url": pdf,
            "spreadsheet_url": self.spreadsheet_url, "pdf_sha256": self.pdf_hash,
            "spreadsheet_sha256": self.spreadsheet_hash,
        }


class RivertonIssuedCollector:
    name = "Riverton issued permits"
    issuing_authority = "Riverton"
    SCOPE_ID = "riverton-three-closed-months-xlsx-pdf-v1"
    interval_hours = 48
    report_url = "https://www.rivertonutah.gov/building/permits-report.php"
    landing_url = report_url

    def collect(self, session: requests.Session | None = None, *, as_of: date | None = None) -> CollectionResult:
        session = session or new_session()
        index = session.get(self.report_url, timeout=35)
        index.raise_for_status()
        reports: list[MonthlyRegister] = []
        for period, urls in self.discover_reports(index.text, as_of or mountain_date(datetime.now(timezone.utc))):
            sheet = session.get(urls["xlsx"], timeout=45)
            sheet.raise_for_status()
            pdf = session.get(urls["pdf"], timeout=45)
            pdf.raise_for_status()
            reports.append(self.parse_pair(period, sheet.content, pdf.content, urls))
        permits, missing_identity, outside_period, missing_date = self.reconcile(reports)
        if not permits:
            raise RuntimeError("Riverton's published reports provide no verified issued permit numbers in the sampled window")
        per_month = ", ".join(f"{report.period:%Y-%m}: {len(report.rows)}" for report in reports)
        latest = max((permit.issued_date for permit in permits if permit.raw["new_building_category"]), default=None)
        note = (
            f"Partial coverage. Official monthly XLSX and PDF registers agree on row counts and dates ({per_month}). "
            f"Matched {len(permits)} individual issued permits to official numbers. Withheld {missing_identity} "
            f"rows without a unique official number, {missing_date} without an issue date, and {outside_period} "
            "outside their report period without corroboration. "
            "Only explicitly described new single-family and multifamily building work qualifies."
        )
        if latest:
            note += f" Latest verified qualifying issuance: {latest}."
        return CollectionResult(
            self.name, permits, self.report_url, note, scope_id=self.SCOPE_ID,
            coverage_metadata={
                "report_scope": "Three closed monthly issued permit report pairs",
                "requested_coverage_start": reports[0].period.isoformat(),
                "requested_coverage_end": reports[-1].period.replace(
                    day=monthrange(reports[-1].period.year, reports[-1].period.month)[1]
                ).isoformat(),
                "coverage_is_partial": bool(missing_identity or missing_date or outside_period),
                "coverage_scope_note": (
                    "The published tables were checked. Some report rows lack an issue date, a stable permit number, "
                    "or support within the reporting window."
                ),
                "coverage_next_step": "Obtain recurring monthly reports with official permit numbers and dates.",
                "raw_source_rows": sum(len(report.rows) for report in reports),
                "source_review_count": missing_identity + missing_date + outside_period,
                "report_periods": [{"month": report.period.isoformat(), "rows": len(report.rows),
                                    "source_url": report.pdf_url, "pdf_sha256": report.pdf_hash,
                                    "spreadsheet_sha256": report.spreadsheet_hash} for report in reports],
            },
        )

    @classmethod
    def discover_reports(cls, html: str, as_of: date) -> list[tuple[date, dict[str, str]]]:
        listings: dict[date, dict[str, str]] = defaultdict(dict)
        for anchor in BeautifulSoup(html, "html.parser").find_all("a", href=True):
            url = urljoin(cls.report_url, anchor["href"])
            parts = urlsplit(url)
            if parts.scheme != "https" or parts.hostname not in {"www.rivertonutah.gov", "rivertonutah.gov"}:
                continue
            match = _FILENAME.fullmatch(parts.path.rsplit("/", 1)[-1])
            if not match or match[1].lower() not in _MONTHS:
                continue
            period = date(int(match[2]), _MONTHS[match[1].lower()], 1)
            if period < as_of.replace(day=1):
                kind = match[3].lower()
                prior = listings[period].get(kind)
                if prior and prior != url:
                    raise ValueError(f"Riverton archive lists conflicting {kind} links for {period:%Y-%m}")
                listings[period][kind] = url
        recent = sorted(listings)[-3:]
        if len(recent) != 3 or any(set(listings[period]) != {"xlsx", "pdf"} for period in recent):
            raise ValueError("Riverton archive is missing a recent monthly XLSX/PDF pair")
        months = [period.year * 12 + period.month for period in recent]
        if months[-1] - months[0] != 2:
            raise ValueError("Riverton archive is missing a recent closed month")
        return [(period, listings[period]) for period in recent]

    @classmethod
    def parse_pair(cls, period: date, sheet: bytes, pdf: bytes, urls: dict[str, str]) -> MonthlyRegister:
        end = period.replace(day=monthrange(period.year, period.month)[1])
        period_label = f"{period:%m/%d/%Y} - {end:%m/%d/%Y}"
        workbook = load_workbook(BytesIO(sheet), read_only=True, data_only=True)
        try:
            if len(workbook.worksheets) != 1:
                raise ValueError("Unexpected Riverton workbook layout")
            worksheet = workbook.active
            worksheet.reset_dimensions()
            rows = cls._parse_workbook(worksheet.values, period_label)
        finally:
            workbook.close()
        pdf_pages: dict[tuple[str, str, date | None], int] = {}
        with pdfplumber.open(BytesIO(pdf)) as document:
            lines = [(page.page_number, line.strip()) for page in document.pages
                     for line in (page.extract_text() or "").splitlines()]
        cls._check_pdf(rows, lines, period_label, pdf_pages)
        return MonthlyRegister(
            period, rows, urls["pdf"], urls["xlsx"], hashlib.sha256(pdf).hexdigest(),
            hashlib.sha256(sheet).hexdigest(), pdf_pages,
        )

    @staticmethod
    def _parse_workbook(values, period_label: str) -> list[RegisterRow]:
        rows: list[RegisterRow] = []
        group = ""
        group_start = 0
        header = None
        seen_title = seen_period = seen_total = False
        for cells in values:
            texts = tuple(_text(value) for value in cells)
            if not any(texts):
                continue
            if seen_total:
                raise ValueError("Unexpected Riverton workbook data after grand total")
            if "Permit Report" in texts:
                seen_title = True
                continue
            first = texts[0]
            if first == period_label:
                seen_period = True
            elif texts == _WITH_ID or texts == _WITHOUT_ID:
                header = texts
            elif first.startswith("Group: ") and not group:
                group, group_start = first.removeprefix("Group: "), len(rows)
            elif first.startswith("Group Total: ") and group and first == f"Group Total: {len(rows) - group_start}":
                group = ""
            elif not group and first == f"Total Records: {len(rows)}":
                seen_total = True
            elif group and header:
                if len(cells) > len(header) and any(texts[len(header):]):
                    raise ValueError("Unexpected fields in Riverton workbook permit row")
                fields = dict(zip(header, (*cells, *([None] * (len(header) - len(cells))))))
                number = _text(fields.get("Permit #"))
                issued = fields["Issue Date"]
                if (issued is not None and not isinstance(issued, date)) or (header == _WITH_ID and not _NUMBER.fullmatch(number)):
                    raise ValueError("Missing permit number or unreadable issue date in Riverton workbook")
                rows.append(RegisterRow(
                    number, issued.date() if isinstance(issued, datetime) else issued, group,
                    _text(fields["Project Description"]), _text(fields["Site Address"]),
                    _text(fields["Primary Contractor"]), _text(fields["Subdivision"]), _text(fields["Status"]),
                    _value(fields["Valuation"]), _value(fields.get("Sq. Ft.")), _text(fields.get("Parcel #")),
                ))
            else:
                raise ValueError("Unrecognized row in Riverton workbook")
        if not (seen_title and seen_period and header and seen_total):
            raise ValueError("Riverton workbook is missing its title, period, header or grand total")
        return rows

    @staticmethod
    def _check_pdf(rows: list[RegisterRow], lines: list[tuple[int, str]], period_label: str,
                   pages: dict[tuple[str, str, date | None], int]) -> None:
        group = ""
        counts: Counter = Counter()
        group_rows = 0
        seen_title = seen_period = seen_total = False
        with_ids = any(row.number for row in rows)
        expected = Counter((row.group, row.number, row.issued) for row in rows)
        for page, line in lines:
            if line == "Permit Report":
                seen_title = True
            elif line == period_label:
                seen_period = True
            elif line.startswith("Group: "):
                if group:
                    raise ValueError("Riverton PDF is missing a group total")
                group, group_rows = line.removeprefix("Group: "), 0
            elif line.startswith("Group Total: "):
                if not group or line != f"Group Total: {group_rows}":
                    raise ValueError("Riverton PDF has a mismatched group total")
                group = ""
            elif line.startswith("Total Records: "):
                seen_total = not group and line.split()[2] == str(len(rows))
            elif group:
                match = (_ID_ROW if with_ids else _DATE_ROW).match(line)
                if match:
                    issue_text = match[2] if with_ids else match[1]
                    key = group, match[1] if with_ids else "", _from_pdf_date(issue_text) if issue_text else None
                    if not issue_text and key not in expected:
                        continue
                    counts[key] += 1
                    group_rows += 1
                    if counts[key] == 1:
                        pages[key] = page
                    else:
                        pages.pop(key, None)
        if not (seen_title and seen_period and seen_total) or counts != expected:
            raise ValueError("Riverton PDF and workbook disagree on permit groups, numbers, dates or totals")

    @classmethod
    def reconcile(cls, reports: list[MonthlyRegister]) -> tuple[list[Permit], int, int, int]:
        by_details: dict[tuple, list[tuple[MonthlyRegister, RegisterRow]]] = defaultdict(list)
        details_by_id: dict[str, set[tuple]] = defaultdict(set)
        missing_date = 0
        for report in reports:
            for row in report.rows:
                if row.issued is None:
                    missing_date += 1
                    continue
                by_details[row.fingerprint].append((report, row))
                if row.number:
                    details_by_id[row.number].add(row.fingerprint)
        permits: list[Permit] = []
        missing_identity = outside_period = 0
        for matches in by_details.values():
            # Some ID-bearing rows appear in a different month than their issue dates.
            # Link them only when the matching issue month supplies one exact row.
            in_month = [(report, row) for report, row in matches if row.issued and row.issued.replace(day=1) == report.period]
            official_ids = {row.number for _, row in matches if row.number}
            if not in_month:
                outside_period += len(matches)
                continue
            if len(in_month) != 1 or len(official_ids) != 1:
                missing_identity += len(in_month)
                continue
            number = next(iter(official_ids))
            if len(details_by_id[number]) != 1:
                missing_identity += len(in_month)
                continue
            month_report, month_row = in_month[0]
            bearing_id = [(report, row) for report, row in matches if row.number]
            if month_row.number:
                id_report, id_row = month_report, month_row
            elif len(bearing_id) == 1:
                id_report, id_row = bearing_id[0]
            else:
                missing_identity += len(in_month)
                continue
            if id_row.issued is None or id_row.status.casefold() != "issued":
                continue
            evidence = id_report.evidence(id_row)
            corroboration = month_report.evidence(month_row) if month_report is not id_report else None
            raw = {
                "lead_stage": "PERMITTED", "date_semantics": "permit_issued_date", "source_kind": SOURCE_KIND,
                "issuing_authority": cls.issuing_authority, "description": id_row.description,
                "subdivision": id_row.subdivision or None, "contractor_role": "Primary Contractor" if id_row.contractor else None,
                "square_feet": float(month_row.square_feet) if month_row.square_feet else None,
                "square_footage_source_url": corroboration["pdf_url"] if corroboration and month_row.square_feet else None,
                "new_building_category": id_row.new_building_category, "official_report_evidence": evidence,
                "corroborating_report_evidence": corroboration,
                "corroborating_source_url": corroboration["pdf_url"] if corroboration else None,
                "source_file_sha256": evidence["pdf_sha256"], "source_edition": evidence["report_month"],
            }
            permits.append(Permit(
                state="UT", jurisdiction=cls.issuing_authority, permit_number=id_row.number,
                issued_date=id_row.issued.isoformat(), permit_type=id_row.group, address=id_row.address,
                source_name=cls.name, source_url=evidence["pdf_url"], project_name=id_row.description or None,
                contractor=id_row.contractor or None, apn=month_row.parcel or None, status=id_row.status,
                valuation=float(id_row.valuation) if id_row.valuation is not None else None, raw=raw,
            ))
        permits.sort(key=lambda permit: (permit.issued_date, permit.permit_number), reverse=True)
        return permits, missing_identity, outside_period, missing_date

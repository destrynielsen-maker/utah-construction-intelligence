from __future__ import annotations

from calendar import month_name
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from io import BytesIO
import re
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup
import pdfplumber

from .base import CollectionResult, new_session
from ..models import Permit
from ..public_contract import mountain_date


MONTHS = {name.casefold(): month for month, name in enumerate(month_name) if name}
MONTH_LABEL = re.compile(r"([A-Za-z]+) (20\d{2})")
PERMIT_NUMBER = re.compile(r"20\d{2}- ?\d{8}")
HEADER = ("PERMIT#", "CLASSIFICATION", "ISSUED DATE", "DESCRIPTION", "PARCEL",
          "ADDRESS", "UNIT", "SQ FT", "ISSUED TO", "VALUATION")
RESIDENTIAL = re.compile(r"(?:R-BLDG (?:SINGLE FAMILY|SFD)|(?:R ?- ?)?SINGLE FAMILY DWELLING) (ATTACHED|DETACHED)", re.I)
RESIDENTIAL_CODE = re.compile(r"R-BLDG SFD (ATT|DET)(?: - SINGLE FAMILY(?: DWELLING)?(?: (ATTACHED|DETACHED))?)?", re.I)
COMMERCIAL = re.compile(r"(?:C-BLDG NEW(?: - COM BUILDING NEW)?|COM BUILDING NEW)", re.I)
BUILDING_EVIDENCE = re.compile(r"\b(?:building|bldg|clinic|warehouse|store|offices?|apartments?|townhomes?)\b", re.I)
SINGLE_HOME_LOT = re.compile(r"^SFR @ (?P<subdivision>.+?) LOT (?P<lot>\d+)\b", re.I)
EXCLUDED_NEW_WORK = re.compile(
    r"\b(?:pool|spa|sign|addition|remodel|alteration|tenant improvement|demolition|accessory|pallet rack(?:ing)?)\b",
    re.I,
)
ARCHIVE_END = date(2026, 9, 30)


def _amount(value: str) -> Decimal | None:
    # Logan's PDFs can insert layout whitespace around a thousands separator.
    normalized = re.sub(r"\s*,\s*", "", value).replace("$", "").strip()
    if normalized in {"", "-"}:
        return None
    try:
        amount = Decimal(normalized)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid Logan report quantity {value}") from exc
    if not amount.is_finite() or amount < 0:
        raise ValueError(f"Invalid Logan report quantity {value}")
    return amount


def _unit_count(value: str) -> int | None:
    if not value:
        return None
    if not value.isdecimal():
        raise ValueError(f"Invalid Logan dwelling-unit quantity {value}")
    return int(value)


def _issued_date(value: str) -> date:
    for date_format in ("%m/%d/%Y", "%m/%d/%y", "%d-%b-%Y", "%d-%b-%y", "%B %d, %Y"):
        try:
            return datetime.strptime(value, date_format).date()
        except ValueError:
            continue
    raise ValueError("Logan permit row has an invalid issue date")


def _residential_category(value: str) -> str | None:
    if match := RESIDENTIAL.fullmatch(value):
        return "MULTIFAMILY" if match[1].upper() == "ATTACHED" else "SINGLE_FAMILY"
    if match := RESIDENTIAL_CODE.fullmatch(value):
        prefix = match[1].upper()
        if not match[2] or match[2].upper().startswith(prefix):
            return "MULTIFAMILY" if prefix == "ATT" else "SINGLE_FAMILY"
    return None


def _issued_header(cells: list[str]) -> bool:
    header = [cell.upper() for cell in cells]
    header[0] = header[0].replace(" ", "")
    if header[0] == "PERMIT":
        header[0] = "PERMIT#"
    if header[2] == "ISSUED":
        header[2] = "ISSUED DATE"
    return tuple(header) == HEADER


@dataclass(frozen=True)
class LoganLine:
    number: str
    classification: str
    issued: date
    description: str
    parcel: str
    address: str
    units: int | None
    area: Decimal | None
    issued_to: str
    valuation: Decimal | None
    page: int

    @classmethod
    def parse(cls, cells: list[str], page: int) -> LoganLine:
        number, classification, issued, description, parcel, address, units, area, issued_to, valuation = cells
        if not classification:
            raise ValueError(f"Logan permit {number} has no classification")
        parsed_area = None if area.upper() == "N/A" else _amount(area)
        return cls(number.replace(" ", ""), classification, _issued_date(issued), description, parcel, address,
                   _unit_count(units), parsed_area, issued_to, _amount(valuation), page)

    @property
    def category(self) -> str | None:
        if residence := _residential_category(self.classification):
            return residence
        if (self.classification.casefold() == "r-single family dwelling" and self.units == 1
                and SINGLE_HOME_LOT.match(self.description) and not EXCLUDED_NEW_WORK.search(self.description)):
            return "SINGLE_FAMILY"
        if (COMMERCIAL.fullmatch(self.classification) and BUILDING_EVIDENCE.search(self.description)
                and not EXCLUDED_NEW_WORK.search(self.description)):
            if re.search(r"\b(?:apt|apartments?|townhomes?)\b", self.description, re.I):
                return "MULTIFAMILY"
            return "COMMERCIAL"
        return None

    def evidence(self, url: str) -> dict:
        return {"address": self.address or None, "parcel": self.parcel or None, "units": self.units,
                "reported_area_sqft": float(self.area) if self.area is not None else None,
                "reported_valuation": float(self.valuation) if self.valuation is not None else None,
                "party_name": self.issued_to or None, "source_url": f"{url}#page={self.page}"}


@dataclass
class LoganMonth:
    period: date
    table_rows: int
    reported_total: int
    number_counts: Counter
    records: list[Permit]
    held: dict[str, str]
    reported_valuation: Decimal


class LoganIssuedCollector:
    name = "Logan issued permits"
    issuing_authority = "Logan"
    landing_url = "https://www.loganutah.gov/government/departments/community_development/building_department/documents.php"
    source_name = "Logan City monthly building permit reports"
    SCOPE_ID = "logan-latest-three-closed-months-v2"
    interval_hours = 24

    def collect(self, session=None, *, today: date | None = None) -> CollectionResult:
        session = session or new_session()
        today = today or mountain_date(datetime.now(timezone.utc))
        response = session.get(self.landing_url, timeout=18)
        response.raise_for_status()
        reports = self.report_links(response.text, response.url, today)[:3]
        if not reports:
            raise RuntimeError("The city lists no recognized Logan monthly permit reports")

        months = []
        for period, url in reports:
            report = session.get(url, timeout=18)
            report.raise_for_status()
            if not self.official_pdf(report.url) or len(report.content) > 2_000_000 or not report.content.startswith(b"%PDF"):
                raise RuntimeError("Logan did not return a recognized city report")
            months.append(self.parse_report(report.content, report.url, period))

        observed = defaultdict(list)
        for month in months:
            for record in month.records:
                observed[record.key].append(record)
        conflicts = {key for key, records in observed.items() if len(records) > 1}
        records = [rows[0] for key, rows in observed.items() if key not in conflicts]
        for record in records:
            if date.fromisoformat(record.issued_date) > ARCHIVE_END:
                record.raw["publication_scope"] = "current"
        counts = ", ".join(
            f"{month.period:%B %Y}: {month.table_rows} table rows, {month.reported_total} reported in subtotals, "
            f"{len(month.number_counts)} distinct numbers, {len(month.held)} held outside scope or for conflicting facts"
            for month in months
        )
        month_end = today.replace(day=1) - timedelta(days=1)
        requested_periods = []
        requested_start = month_end.replace(day=1)
        for _ in range(3):
            requested_periods.append(requested_start)
            requested_start = (requested_start - timedelta(days=1)).replace(day=1)
        actual_periods = {month.period for month in months}
        missing = [period.strftime("%B %Y") for period in requested_periods if period not in actual_periods]
        coverage_note = (
            "The city index does not list these closed reporting months: " + ", ".join(missing) + "."
            if missing else "The latest three closed Logan City monthly reports were checked."
        )
        qualifying = sum(bool(row.raw.get("logan_new_building_category")) for row in records)
        note = (
            f"{coverage_note} {counts}. "
            f"{len(records)} accepted unique permits including {qualifying} new-building records, "
            f"{len(conflicts)} additional numbers held for cross-report conflicts. "
            "The report lists parties as Issued To. Current permit status and contractor role are unspecified."
        )
        known_dates = sorted(row.issued_date for row in records)
        metadata = {
            "report_scope": "Three latest published Logan City monthly issue reports",
            "coverage_is_partial": bool(missing or conflicts or any(month.held for month in months)),
            "coverage_scope_note": coverage_note,
            "coverage_next_step": "Check the index for newer city editions or obtain the missing monthly registers.",
            "requested_coverage_start": requested_periods[-1].isoformat(),
            "requested_coverage_end": month_end.isoformat(),
            "verified_coverage_start": known_dates[0] if known_dates else None,
            "verified_coverage_end": known_dates[-1] if known_dates else None,
            "source_review_count": len(conflicts) + sum(len(month.held) for month in months),
            "raw_source_rows": sum(month.table_rows for month in months),
            "report_periods": sorted(month.period.strftime("%Y-%m") for month in months),
        }
        return CollectionResult(self.name, records, self.landing_url, note, scope_id=self.SCOPE_ID,
                                coverage_metadata=metadata)

    @staticmethod
    def official_pdf(value: str) -> bool:
        url = urlsplit(value)
        return url.scheme == "https" and not (url.username or url.password) and url.path.casefold().endswith(".pdf") and (
            url.hostname in {"www.loganutah.gov", "loganutah.gov"} and url.path.startswith("/departments/comdev/building/")
            or url.hostname == "cms9files.revize.com" and url.path.startswith("/loganut/departments/comdev/building/")
        )

    @classmethod
    def report_links(cls, html: str, url: str, today: date) -> list[tuple[date, str]]:
        soup = BeautifulSoup(html, "html.parser")
        base = soup.find("base", href=True)
        base_url = urljoin(url, base["href"]) if base else url
        reports = {}
        for heading in soup.select("h3.docs-toggle"):
            if "Building Permit Monthly Reports" not in heading.get_text(" ", strip=True):
                continue
            category = heading.find_next_sibling("div")
            if category is None:
                continue
            for anchor in category.select("ul.file-group a[href]"):
                match = MONTH_LABEL.fullmatch(anchor.get_text(" ", strip=True))
                linked = urljoin(base_url, anchor["href"])
                if not match or match[1].casefold() not in MONTHS or not cls.official_pdf(linked):
                    continue
                period = date(int(match[2]), MONTHS[match[1].casefold()], 1)
                if period >= today.replace(day=1):
                    continue
                if reports.setdefault(period, linked) != linked:
                    raise RuntimeError(f"Multiple Logan reports are listed for {period:%B %Y}")
        return sorted(reports.items(), reverse=True)

    @classmethod
    def parse_report(cls, content: bytes, url: str, period: date) -> LoganMonth:
        with pdfplumber.open(BytesIO(content)) as pdf:
            rows = [(page.page_number, cells) for page in pdf.pages
                    for table in page.extract_tables() for cells in table]
        return cls.parse_cells(rows, url, period, sha256(content).hexdigest())

    @classmethod
    def parse_cells(cls, rows, url: str, period: date, digest: str) -> LoganMonth:
        expected_title = f"LOGAN CITY BUILDING PERMIT MONTHLY REPORT - {month_name[period.month]} {period.year}".upper()
        seen_title = False
        summary = None
        rows_by_number = defaultdict(list)
        group = []
        subtotal_sum = 0
        valuation_sum = Decimal(0)
        grand_valuation = None
        header_page = None
        for page, raw_cells in rows:
            cells = [" ".join((cell or "").split()) for cell in raw_cells]
            if not any(cells):
                continue
            first = cells[0].upper()
            if len(cells) != len(HEADER):
                raise RuntimeError("Logan's permit table column count changed")
            if first.startswith("LOGAN CITY BUILDING PERMIT MONTHLY REPORT"):
                if first != expected_title:
                    raise RuntimeError("Logan's printed report month differs from the index")
                seen_title = True
            elif _issued_header(cells):
                header_page = page
            elif header_page != page or summary is not None:
                raise RuntimeError("Logan returned rows outside the recognized permit table")
            elif first == "TOTAL":
                printed = _unit_count(cells[1])
                units = sum(line.units or 0 for line in group)
                unit_subtotal = (group and all(_residential_category(line.classification) and line.units for line in group)
                                 and printed == units == _unit_count(cells[6]))
                if printed != len(group) and not unit_subtotal:
                    raise RuntimeError(f"Logan permit subtotal did not reconcile ({printed} listed, {len(group)} lines)")
                line_valuation = sum((line.valuation or Decimal(0) for line in group), Decimal(0))
                if _amount(cells[9]) != line_valuation:
                    raise RuntimeError("Logan printed valuation subtotal does not match its permit lines")
                subtotal_sum += printed
                valuation_sum += line_valuation
                group = []
            elif first == "GRAND TOTAL":
                summary = _unit_count(cells[1])
                grand_valuation = _amount(cells[9])
            elif PERMIT_NUMBER.fullmatch(cells[0]):
                line = LoganLine.parse(cells, page)
                rows_by_number[line.number].append(line)
                group.append(line)
            else:
                raise RuntimeError("Logan returned an unrecognized permit-table row")

        if not seen_title or summary is None or summary != subtotal_sum or grand_valuation != valuation_sum or group:
            raise RuntimeError("Logan report title or grand total did not reconcile")

        records = []
        held = {}
        for number, lines in rows_by_number.items():
            if any(line.issued.replace(day=1) != period for line in lines):
                held[number] = "Printed issue date outside the report month"
            elif len(lines) > 1 and not cls.confirmed_unit_rows(lines):
                held[number] = "Repeated number with unresolved unit, status or address scope"
            else:
                records.append(cls.to_permit(lines, url, period, digest))
        counts = Counter({number: len(lines) for number, lines in rows_by_number.items()})
        return LoganMonth(period, sum(counts.values()), summary, counts, records, held, valuation_sum)

    @staticmethod
    def confirmed_unit_rows(lines: list[LoganLine]) -> bool:
        return (
            lines[0].category == "MULTIFAMILY"
            and all(line.units == 1 and line.address and line.parcel for line in lines)
            and len({(line.issued, line.classification, line.description, line.issued_to) for line in lines}) == 1
            and len({line.address.casefold() for line in lines}) == len(lines)
        )

    @classmethod
    def to_permit(cls, lines: list[LoganLine], url: str, period: date, digest: str) -> Permit:
        first = lines[0]
        single_line = len(lines) == 1
        parcels = {line.parcel for line in lines}
        lot = SINGLE_HOME_LOT.match(first.description) if single_line and first.category == "SINGLE_FAMILY" else None
        return Permit(
            "UT", cls.issuing_authority, first.number, first.issued.isoformat(), first.classification,
            " | ".join(sorted({line.address for line in lines if line.address})),
            cls.source_name, f"{url}#page={first.page}", project_name=first.description or None,
            units=first.units if single_line else sum(line.units for line in lines),
            valuation=float(first.valuation) if single_line and first.valuation is not None else None,
            apn=(first.parcel or None) if len(parcels) == 1 else None,
            raw={"lead_stage": "PERMITTED", "date_semantics": "permit_issued_date",
                 "source_kind": "logan_building_permit_report", "publication_scope": "historical",
                 "description": first.description,
                 "agency_report_month": period.isoformat(), "source_file_sha256": digest,
                 "square_footage": float(first.area) if single_line and first.area is not None else None,
                 "square_footage_source_url": f"{url}#page={first.page}" if single_line and first.area is not None else None,
                 "logan_new_building_category": first.category,
                 **({"subdivision": lot["subdivision"], "lot": lot["lot"]} if lot else {}),
                 "reported_party_name": first.issued_to or None, "reported_party_role": "Issued To (city report)",
                 "unit_rows": [line.evidence(url) for line in lines] if not single_line else []},
        )

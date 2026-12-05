from __future__ import annotations

from calendar import month_name, monthrange
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from io import BytesIO
import re
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup
import pdfplumber

from .base import CollectionResult, new_session
from ..models import Permit


MONTHS = {name.casefold(): month for month, name in enumerate(month_name) if name}
MONTH_LABEL = re.compile(r"([A-Za-z]+) (20\d{2})")
PERMIT_NUMBER = re.compile(r"20\d{2}-\d{8}")
HEADER = ("PERMIT#", "CLASSIFICATION", "ISSUED DATE", "DESCRIPTION", "PARCEL",
          "ADDRESS", "UNIT", "SQ FT", "ISSUED TO", "VALUATION")
RESIDENTIAL = re.compile(r"(?:R-BLDG SINGLE FAMILY|SINGLE FAMILY DWELLING) (ATTACHED|DETACHED)", re.I)
COMMERCIAL = re.compile(r"(?:C-BLDG NEW(?: - COM BUILDING NEW)?|COM BUILDING NEW)", re.I)
BUILDING_EVIDENCE = re.compile(r"\b(?:building|bldg|clinic|warehouse|store|office|apartments?|townhomes?)\b", re.I)
EXCLUDED_COMMERCIAL_WORK = re.compile(
    r"\b(?:pool|spa|sign|addition|remodel|alteration|tenant improvement|demolition|accessory|pallet rack(?:ing)?)\b",
    re.I,
)
ARCHIVE_PERIODS = tuple(date(2026, month, 1) for month in (9, 8, 7))


def _amount(value: str) -> Decimal | None:
    normalized = value.replace(",", "").replace("$", "").strip()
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
    if not re.fullmatch(r"\d{1,2}/\d{1,2}/(?:20\d{2}|\d{2})", value):
        raise ValueError("Logan permit row has an invalid issue date")
    return datetime.strptime(value, "%m/%d/%Y" if len(value.rsplit("/", 1)[-1]) == 4 else "%m/%d/%y").date()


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
        return cls(number, classification, _issued_date(issued), description, parcel, address,
                   _unit_count(units), _amount(area), issued_to, _amount(valuation), page)

    @property
    def category(self) -> str | None:
        if residence := RESIDENTIAL.fullmatch(self.classification):
            return "MULTIFAMILY" if residence[1].casefold() == "attached" else "SINGLE_FAMILY"
        if (COMMERCIAL.fullmatch(self.classification) and BUILDING_EVIDENCE.search(self.description)
                and not EXCLUDED_COMMERCIAL_WORK.search(self.description)):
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
    SCOPE_ID = "logan-july-september-2026-archive-v1"

    def collect(self, session=None, *, today: date | None = None) -> CollectionResult:
        session = session or new_session()
        today = today or date.today()
        response = session.get(self.landing_url, timeout=18)
        response.raise_for_status()
        reports = dict(self.report_links(response.text, response.url, today))
        if not set(ARCHIVE_PERIODS) <= reports.keys():
            raise RuntimeError("The verified July–September 2026 Logan reports are not all listed")

        months = []
        for period in ARCHIVE_PERIODS:
            report = session.get(reports[period], timeout=18)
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
        counts = ", ".join(
            f"{month.period:%B %Y}: {month.table_rows} table rows, {month.reported_total} reported in subtotals, "
            f"{len(month.number_counts)} distinct numbers, {len(month.held)} held outside scope or for conflicting facts"
            for month in months
        )
        latest, earliest = months[0].period, months[-1].period
        end = latest.replace(day=monthrange(latest.year, latest.month)[1])
        qualifying = sum(bool(row.raw.get("logan_new_building_category")) for row in records)
        note = (
            f"Historical City of Logan reports from {earliest.isoformat()} through {end.isoformat()}. {counts}. "
            f"{len(records)} accepted unique permits including {qualifying} new-building records, "
            f"{len(conflicts)} additional numbers held for cross-report conflicts. "
            "The report lists parties as Issued To. Current permit status and contractor role are unspecified."
        )
        return CollectionResult(self.name, records, self.landing_url, note, scope_id=self.SCOPE_ID)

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
            elif (first.replace(" ", ""), *[cell.upper() for cell in cells[1:]]) == HEADER:
                header_page = page
            elif header_page != page or summary is not None:
                raise RuntimeError("Logan returned rows outside the recognized permit table")
            elif first == "TOTAL":
                printed = _unit_count(cells[1])
                units = sum(line.units or 0 for line in group)
                unit_subtotal = (group and all(RESIDENTIAL.fullmatch(line.classification) and line.units for line in group)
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
                 "reported_party_name": first.issued_to or None, "reported_party_role": "Issued To (city report)",
                 "unit_rows": [line.evidence(url) for line in lines] if not single_line else []},
        )

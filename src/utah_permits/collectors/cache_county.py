from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

from bs4 import BeautifulSoup

from .base import CollectionResult, new_session
from ..models import Permit
from ..public_contract import mountain_date


CACHE_COUNTY_BUILDING = "https://www.cachecounty.gov/building/"
CACHE_COUNTY_REGISTER = CACHE_COUNTY_BUILDING + "current-building-permits.html"
SOURCE_KIND = "cache_county_building_register"
CACHE_COUNTY_SERVICE_AREAS = {
    "Amalga", "Avon", "Benson", "Cornish", "Cove", "Hyrum", "Millville", "Paradise", "Petersboro",
    "Providence", "Richmond", "River Heights", "Smithfield", "Trenton", "Wellsville",
}
_NUMBER = re.compile(r"\d{4,8}")
_HEADINGS = ["Permit", "Permit Holder", "Address", "Parcel", "Structure"]


class CacheCountyCollector:
    name = "Cache County building permits"
    issuing_authority = "Cache County"
    SCOPE_ID = "cache-county-public-monthly-issue-register-v1"
    landing_url = CACHE_COUNTY_REGISTER
    interval_hours = 48

    def collect(self, session=None, *, today: date | None = None) -> CollectionResult:
        session = session or new_session()
        today = today or mountain_date(datetime.now(timezone.utc))
        cutoff = today - timedelta(days=90)
        periods = sorted({(cutoff + timedelta(days=day)).replace(day=1) for day in range(91)})
        current = session.get(self.landing_url, timeout=15)
        current.raise_for_status()
        selected = self._archive(current.text)
        rows = {}
        edition_totals = []
        for period in periods:
            if period not in selected:
                raise RuntimeError(f"Cache County's archive does not list {period:%B %Y}")
            url = f"{self.landing_url}?date={period.year}-{period.month}"
            if period == periods[-1]:
                permits, parsed = self.parse_report(current.text, url, period, today)
            else:
                response = session.get(url, timeout=15)
                response.raise_for_status()
                permits, parsed = self.parse_report(response.text, url, period, today)
            edition_totals.append((period, parsed))
            for permit in permits:
                prior = rows.setdefault(permit.key, permit)
                if prior is not permit and prior.to_dict() != permit.to_dict():
                    raise RuntimeError(f"Cache County published conflicting records for {permit.permit_number}")
        if not rows:
            raise RuntimeError("Cache County yielded no issued rows from the checked archive")
        issue_dates = [permit.issued_date for permit in rows.values()]
        scope = "Cache County's published daily issue groups in linked monthly editions overlapping 90 days"
        gap = ("The County register supports individual issuance and structure types for its service areas. "
               "The archive supplies no independent issue total, later status, valuation, or verified contractor role.")
        note = "; ".join(f"{period:%B %Y}: {total} dated rows" for period, total in edition_totals)
        return CollectionResult(
            self.name, list(rows.values()), self.landing_url, note, scope_id=self.SCOPE_ID,
            coverage_metadata={
                "report_scope": scope,
                "coverage_scope_note": gap,
                "coverage_is_partial": True,
                "coverage_next_step": "Check the county's archive for newly published issue days and reconcile missing fields against a dated official register.",
                "requested_coverage_start": periods[0].isoformat(),
                "requested_coverage_end": today.isoformat(),
                "verified_coverage_start": min(issue_dates),
                "verified_coverage_end": max(issue_dates),
                "raw_source_rows": sum(total for _, total in edition_totals),
                "duplicate_or_child_rows": sum(total for _, total in edition_totals) - len(rows),
                "source_review_count": 0,
                "report_periods": [period.strftime("%Y-%m") for period in periods],
            },
        )

    @staticmethod
    def _archive(html: str) -> set[date]:
        periods = set()
        for option in BeautifulSoup(html, "html.parser").select("#yearSelect option"):
            if match := re.fullmatch(r"(20\d{2})-(0?[1-9]|1[0-2])", option.get("value", "")):
                periods.add(date(int(match[1]), int(match[2]), 1))
        return periods

    @classmethod
    def parse_report(cls, html: str, url: str, period: date, today: date) -> tuple[list[Permit], int]:
        soup = BeautifulSoup(html, "html.parser")
        archive = soup.select_one("#yearSelect")
        heading = archive.find_next_sibling("h2") if archive else None
        if heading is None or heading.get_text(" ", strip=True) != f"{period:%B %Y} Building Permits":
            raise RuntimeError(f"Cache County returned an unexpected edition for {period:%B %Y}")
        tables = heading.find_next_siblings("table")
        if not tables:
            raise RuntimeError(f"Cache County's {period:%B %Y} page has no verifiable issue groups")
        rows = {}
        raw_count = 0
        for table in tables:
            date_label = table.find_previous_sibling("b")
            if date_label is None or str(date_label.previous_sibling).strip() != "Issue Date:":
                raise RuntimeError("Cache County's report has a table without an explicit issue date")
            day = datetime.strptime(date_label.get_text(" ", strip=True), "%B %d, %Y").date()
            if day.replace(day=1) != period or day > today:
                raise RuntimeError("Cache County's report contains an out-of-period issue date")
            table_rows = table.find_all("tr", recursive=False)
            # The county closes its TH labels with TD end tags, which nests
            # headers in html.parser. The first text belongs to each label.
            headings = [next(cell.stripped_strings, "") for cell in table_rows[0].find_all("th")] if table_rows else []
            if headings != _HEADINGS or len(table_rows) < 2:
                raise RuntimeError("Cache County's issue-date table has an unexpected schema")
            for row in table_rows[1:]:
                cells = [cell.get_text(" ", strip=True) for cell in row.find_all("td", recursive=False)]
                if len(cells) != len(_HEADINGS) or not _NUMBER.fullmatch(cells[0]) or not cells[2] or not cells[4]:
                    raise RuntimeError("Cache County's report contains a malformed permit row")
                permit = cls._permit(cells, day, url, period)
                prior = rows.setdefault(permit.key, permit)
                if prior is not permit and prior.to_dict() != permit.to_dict():
                    raise RuntimeError(f"Cache County published conflicting rows for {permit.permit_number}")
                raw_count += 1
        return list(rows.values()), raw_count

    @classmethod
    def _permit(cls, cells: list[str], day: date, url: str, period: date) -> Permit:
        number, holder, address, parcel, structure = cells
        address = re.sub(r" *, *", ", ", address)
        field = address.rsplit(", ", 1)[1] if ", " in address else ""
        if field in CACHE_COUNTY_SERVICE_AREAS:
            area = field
        elif re.match(r"county\s*-", field, re.IGNORECASE):
            area = "Unincorporated Cache County"
        else:
            area = None
        return Permit(
            "UT", cls.issuing_authority, number, day.isoformat(), structure, address,
            "Cache County Building Department", url, apn=parcel or None,
            raw={
                "source_kind": SOURCE_KIND,
                "lead_stage": "PERMITTED",
                "date_semantics": "permit_issued_date",
                "source_edition": period.strftime("%Y-%m"),
                "reported_party_name": holder or None,
                "reported_party_role": "Permit holder (county register)" if holder else None,
                "permitting_service_area": area,
                "service_area_evidence_url": CACHE_COUNTY_BUILDING if area else None,
            },
        )

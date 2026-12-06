from __future__ import annotations

import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote

from bs4 import BeautifulSoup

from .base import CollectionResult, new_session
from ..models import Permit
from ..public_contract import mountain_date


SOURCE_KIND = "draper_lama_issued_register"
HEADERS = (
    "Permit Number", "Permit Type", "Work Class", "Permit Status", "Issued Date", "Valuation",
    "Description", "Site Address", "Parcel Number", "Subdivision", "Lot Number",
)
PERMIT_NUMBER = re.compile(r"[A-Z][A-Z0-9]*-\d{1,8}-20\d{2}")
VALUATION = re.compile(r"(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d{1,2})?")
ISSUED_STATUSES = {
    "issuance", "issued", "inspections complete", "finaled", "finalize", "permit extension", "closed",
    "complete", "completed", "finalized", "revoked", "void", "canceled", "cancelled", "expired", "withdrawn",
}
BUILDING_USES = {
    "SINGLE_FAMILY": re.compile(r"\b(?:SFD|single[- ]family|new (?:house|home|residence))\b", re.I),
    "MULTIFAMILY": re.compile(r"\b(?:multi[- ]?family|apartments?|town[- ]?homes?|townhouses?|duplex|triplex|fourplex)\b", re.I),
    "COMMERCIAL": re.compile(r"\b(?:commercial|showroom|offices?|retail|warehouses?|industrial|institutional)\b", re.I),
}
NON_NEW_SCOPE = re.compile(
    r"\b(?:remodel(?:ing)?|renovation|addition|tenant (?:finish|improvement)|accessory (?:dwelling|building)|"
    r"(?:D)?ADU|existing (?:building|structure))\b", re.I,
)


class DraperIssuedCollector:
    name = "Draper issued building permits"
    issuing_authority = "Draper"
    SCOPE_ID = "draper-building-60-day-issued-register-v1"
    interval_hours = 24
    # This is the redirect target of the city's public Open Data report View button.
    landing_url = "https://draper.onlama.com/Dashboard.aspx?report=BLDPRMTS"

    def collect(self, session=None, *, today: date | None = None) -> CollectionResult:
        session = session or new_session()
        today = today or mountain_date(datetime.now(timezone.utc))
        response = session.get(self.landing_url, timeout=30)
        response.raise_for_status()
        if response.url != self.landing_url or len(response.content) > 2_000_000:
            raise RuntimeError("Draper's anonymous issued report did not return the expected public page")
        rows = self.report_rows(response.text)
        permits, duplicate_rows, held = self.parse_rows(rows, today)
        if not permits:
            raise RuntimeError("Draper's official report has no usable dated Building permits in its stated window")
        latest = max(permit.issued_date for permit in permits)
        note = (
            f"Draper's rolling 60-day official register returned {len(rows)} rows across all permit types. "
            f"Collected {len(permits)} individual issued Building permits through {latest}. "
            f"Removed {duplicate_rows} repeated Building rows and held {len(held)} for review. "
            "The report includes work class, issue date, site and reported valuation. It has no contractor field."
        )
        if held:
            note += " Permit numbers held for review include " + ", ".join(sorted(held)) + "."
        return CollectionResult(
            self.name, permits, self.landing_url, note, scope_id=self.SCOPE_ID,
            coverage_metadata={
                "report_scope": "Draper City rolling 60-day Building permit issuance report",
                "coverage_scope_note": "Verified city building issuance within its rolling report. Older permits are retained when previously observed.",
                "coverage_is_partial": bool(held),
                "coverage_next_step": "Obtain a dated city Building permit register for activity outside the rolling 60-day report.",
                "raw_source_rows": len(rows),
                "duplicate_or_child_rows": duplicate_rows,
                "source_review_count": len(held),
            },
        )

    @staticmethod
    def report_rows(html: str) -> list[tuple[str, ...]]:
        soup = BeautifulSoup(html, "html.parser")
        reports = [table for table in soup.find_all("table")
                   if tuple(cell.get_text(" ", strip=True) for cell in table.find_all("th")) == HEADERS]
        if len(reports) != 1:
            raise RuntimeError("Draper did not return the issued report's expected column headings")
        rows = []
        for row in reports[0].find_all("tr"):
            cells = tuple(cell.get_text(" ", strip=True) for cell in row.find_all("td", recursive=False))
            if not cells and row.find("th", recursive=False):
                continue
            if len(cells) != len(HEADERS):
                raise RuntimeError("Draper's official issued report changed its table structure")
            rows.append(cells)
        return rows

    @classmethod
    def parse_rows(cls, rows: list[tuple[str, ...]], today: date) -> tuple[list[Permit], int, dict[str, str]]:
        grouped = defaultdict(list)
        earliest = today - timedelta(days=60)
        for row in rows:
            if row[1].casefold() == "building":
                if not PERMIT_NUMBER.fullmatch(row[0]):
                    raise RuntimeError("Draper's Building report contains an unrecognized permit identifier")
                grouped[row[0]].append(row)
        records = []
        duplicate_rows = 0
        held = {}
        for number, observed in grouped.items():
            unique = set(observed)
            duplicate_rows += len(observed) - len(unique)
            if len(unique) != 1:
                held[number] = "Official rows disagree about the same permit number"
                continue
            _, _, work, status, date_text, valuation, description, address, parcel, subdivision, lot = observed[0]
            try:
                issued = datetime.strptime(date_text, "%m/%d/%Y").date()
            except ValueError:
                held[number] = "No usable official issue day"
                continue
            if not (earliest <= issued <= today) or status.casefold() not in ISSUED_STATUSES or not (work and address):
                held[number] = "Out-of-window issue day or unverified work, status or site address"
                continue
            # The city has no verified contractor field. Trim applicant-entered license/contact notes.
            description = re.split(r"\bContractor License (?:Number|No\.?)\s*:", description, maxsplit=1, flags=re.I)[0].strip()
            category = cls.building_category(work, description)
            amount = valuation.lstrip("$").strip()
            phase = re.search(r"\bphase\s+\d+[A-Za-z]?\b", subdivision, re.I)
            records.append(Permit(
                "UT", cls.issuing_authority, number, issued.isoformat(), work, address,
                "Draper City Open Data issued building permits", f"{cls.landing_url}#:~:text={quote(number)}",
                apn=parcel or None, status=status,
                valuation=float(amount.replace(",", "")) if VALUATION.fullmatch(amount) else None,
                raw={
                    "lead_stage": "PERMITTED", "date_semantics": "permit_issued_date", "source_kind": SOURCE_KIND,
                    "description": description or None, "work_classification": work, "new_building_category": category,
                    "subdivision": subdivision or None, "lot_number": lot or None,
                    "phase": phase[0] if phase else None,
                    "publication_scope": "historical" if status.casefold() in {"inspections complete", "finalize"} else None,
                },
            ))
        return records, duplicate_rows, held

    @staticmethod
    def building_category(work: str, description: str) -> str | None:
        if work.casefold() != "new building" or NON_NEW_SCOPE.search(description):
            return None
        categories = [category for category, expression in BUILDING_USES.items() if expression.search(description)]
        return categories[0] if len(categories) == 1 else None

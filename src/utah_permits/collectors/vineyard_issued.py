from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
from urllib.parse import urljoin, urlsplit

import pdfplumber
import requests
from bs4 import BeautifulSoup

from ..models import Permit
from ..public_contract import mountain_date
from .base import CollectionResult, new_session


SOURCE_KIND = "vineyard_active_building_permits"
_EDITION = re.compile(r"Active Building Permits (0?[1-9]|1[0-2])\.(20\d{2})", re.I)
_COLUMNS = ("date", "Permit #", "Permit type", "description", "Builder", "subdivision", "Lot #",
            "street address", "Parcel Number", "Valuation")
_PERMIT_NUMBER = re.compile(r"[A-Z]{0,12}\d{2}-\d{2,7}(?:\.\d{1,3})?")
_ISSUE_DATE = re.compile(r"\d{1,2}/\d{1,2}/\d{2}")
_MONEY = re.compile(r"\$?\d[\d,]*(?:\.\d{1,2})?")
_PARCEL = re.compile(r"\d{2}:?\d{3}:?\d{4}(?:-\d{4})?")
_TOTAL = re.compile(r"\brecords 1 to (\d+) of (\d+)\b", re.I)


def _clean(cell: str | None) -> str:
    return " ".join((cell or "").split())


def _amount(cell: str) -> Decimal:
    if not _MONEY.fullmatch(cell):
        raise ValueError("Vineyard's report contains an unreadable valuation")
    return Decimal(cell.replace(",", "").removeprefix("$"))


class VineyardIssuedCollector:
    name = "Vineyard issued permits"
    issuing_authority = "Vineyard"
    SCOPE_ID = "vineyard-active-issue-date-pdf-v1"
    interval_hours = 24
    required_coverage_metadata = ("report_periods",)
    landing_url = "https://www.vineyardutah.gov/government/resource_documents.php"

    def collect(self, session: requests.Session | None = None, *, today: date | None = None) -> CollectionResult:
        today = today or mountain_date(datetime.now(timezone.utc))
        session = session or new_session()
        index = session.get(self.landing_url, timeout=24)
        index.raise_for_status()
        period, url = self.report_link(index.text, today)
        report = session.get(url, timeout=40)
        report.raise_for_status()
        if not self._city_file(report.url) or not report.content.startswith(b"%PDF") or len(report.content) > 3_000_000:
            raise ValueError("Vineyard did not return a usable city permit PDF")
        permits, total_value = self.parse_report(report.content, url, today)
        newest = max(permit.issued_date for permit in permits)
        earliest = min(permit.issued_date for permit in permits)
        cutoff = today - timedelta(days=90)
        recent = sum(permit.issued_date >= cutoff.isoformat() for permit in permits)
        children = sum(permit.raw.get("related_permit_number") is not None for permit in permits)
        note = (f"Partial coverage. The {period:%B %Y} city active-permit report reconciles {len(permits)} issued permit "
                f"numbers and its printed valuation total. {recent} rows are in the last 90 days. "
                f"Latest verified issuance is {newest}. The report only lists permits in the city's active snapshot.")
        metadata = {
            "report_scope": "Latest city active building permits snapshot",
            "requested_coverage_start": cutoff.isoformat(), "requested_coverage_end": today.isoformat(),
            "coverage_is_partial": True,
            "coverage_scope_note": "Issue dates are shown for individually listed permits. The snapshot omits permits outside the city's active inventory.",
            "coverage_next_step": "Compare the city snapshot with a dated register of all permits issued during one closed month.",
            "raw_source_rows": len(permits), "duplicate_or_child_rows": children, "source_review_count": 0,
            "report_periods": [{"edition": period.strftime("%Y-%m"), "oldest_issue_date": earliest,
                                "latest_issue_date": newest, "reported_total": len(permits),
                                "reported_valuation_total": str(total_value), "source_url": url,
                                "pdf_sha256": sha256(report.content).hexdigest()}],
        }
        return CollectionResult(self.name, permits, self.landing_url, note, scope_id=self.SCOPE_ID, coverage_metadata=metadata)

    @staticmethod
    def _city_file(url: str) -> bool:
        parts = urlsplit(url)
        if parts.scheme != "https" or not parts.path.lower().endswith(".pdf"):
            return False
        return parts.hostname in {"vineyardutah.gov", "www.vineyardutah.gov"} or (
            parts.hostname == "cms3.revize.com" and parts.path.startswith("/revize/vineyard/")
        )

    @classmethod
    def report_link(cls, html: str, today: date) -> tuple[date, str]:
        links: dict[date, set[str]] = {}
        for a in BeautifulSoup(html, "html.parser").select("a[href]"):
            label = _EDITION.fullmatch(_clean(a.get_text(" ", strip=True)))
            if label:
                url = requests.utils.requote_uri(urljoin(cls.landing_url, a["href"]))
                month = date(int(label[2]), int(label[1]), 1)
                if month <= today and cls._city_file(url):
                    links.setdefault(month, set()).add(url)
        if not links or len(links[max(links)]) != 1:
            raise ValueError("Vineyard did not list one identifiable latest active building permit report")
        month = max(links)
        return month, next(iter(links[month]))

    @classmethod
    def parse_report(cls, content: bytes, official_url: str, today: date) -> tuple[list[Permit], Decimal]:
        permits: dict[str, Permit] = {}
        subtotals: set[Decimal] = set()
        counts: list[tuple[int, int]] = []
        compiled_valuation = Decimal(0)
        cutoff = today - timedelta(days=90)
        report_hash = sha256(content).hexdigest()
        with pdfplumber.open(BytesIO(content)) as pdf:
            if not 0 < len(pdf.pages) <= 100:
                raise ValueError("Vineyard active permit report page count is outside the supported scope")
            for page in pdf.pages:
                page_text = page.extract_text() or ""
                if page.page_number == 1 and not re.search(r"^Issue Date\s*$", page_text, re.M | re.I):
                    raise ValueError("Vineyard's PDF does not identify the date column as Issue Date")
                counts.extend(tuple(map(int, hit)) for hit in _TOTAL.findall(page_text))
                tables = page.extract_tables()
                if len(tables) != 1 or tuple(map(_clean, tables[0][0][-10:])) != _COLUMNS:
                    raise ValueError(f"Vineyard active permits page {page.page_number} has unexpected columns")
                subtotal_rows = 0
                for row in tables[0][1:]:
                    cells = tuple(map(_clean, row[-10:]))
                    if len(cells) != 10:
                        raise ValueError("Vineyard active permit report has an incomplete row")
                    if cells[0] == "Subtotal:":
                        subtotals.add(_amount(cells[-1]))
                        subtotal_rows += 1
                        continue
                    permit = cls._permit(cells, f"{official_url}#page={page.page_number}", today, cutoff, report_hash)
                    if permit.permit_number in permits:
                        raise ValueError("Vineyard active permits contains a repeated official permit number")
                    permits[permit.permit_number] = permit
                    if cells[-1]:
                        compiled_valuation += _amount(cells[-1])
                if subtotal_rows != 1:
                    raise ValueError(f"Vineyard active permits page {page.page_number} lacks its printed subtotal")
        if not permits or counts != [(len(permits), len(permits))] or subtotals != {compiled_valuation}:
            raise ValueError("Vineyard active permits disagree with the printed record count or valuation total")
        for permit in permits.values():
            number = permit.permit_number
            if permit.permit_type == "Townhome Unit" and "." in number:
                parent = permits.get(number.rsplit(".", 1)[0])
                if parent and parent.permit_type == "Townhome" and parent.raw["subdivision"] == permit.raw["subdivision"]:
                    permit.raw["related_permit_number"] = parent.permit_number
                    parent.raw.setdefault("related_child_permit_numbers", []).append(number)
        return list(permits.values()), compiled_valuation

    @classmethod
    def _permit(cls, cells: tuple[str, ...], url: str, today: date, cutoff: date, report_hash: str) -> Permit:
        date_text, number, kind, description, builder, subdivision, lot, address, parcel, valuation = cells
        if not (_ISSUE_DATE.fullmatch(date_text) and _PERMIT_NUMBER.fullmatch(number) and kind):
            raise ValueError("Vineyard active permit is missing an official number, issue date or type")
        issued = datetime.strptime(date_text, "%m/%d/%y").date()
        if not date(2000, 1, 1) <= issued <= today:
            raise ValueError("Vineyard active permit lists an invalid or future issue date")
        category, units = cls._new_build_kind(kind, description) if address else (None, None)
        builder_printed = builder if builder.casefold() not in {"", "n/a", "na", "owner/builder"} else None
        phase = re.search(r"\b(?:phase|ph)\s+(\d+[A-Z]?)\b", description, re.I)
        return Permit(
            state="UT", jurisdiction=cls.issuing_authority, permit_number=number, issued_date=issued.isoformat(),
            permit_type=kind, address=address, source_name=cls.name, source_url=url,
            project_name=description or None, contractor=builder_printed, status="Issued",
            valuation=float(_amount(valuation)) if valuation else None, units=units,
            apn=parcel if _PARCEL.fullmatch(parcel) else None,
            raw={
                "lead_stage": "PERMITTED", "date_semantics": "permit_issued_date", "source_kind": SOURCE_KIND,
                "issuing_authority": cls.issuing_authority, "record_url": url, "new_building_category": category,
                "publication_scope": "historical" if issued < cutoff else "current",
                "description": description, "subdivision": subdivision or None,
                "lot": lot if lot.casefold() not in {"", "n/a", "na", "unknown"} else None,
                "phase": phase[1] if phase else None, "contractor_role": "Builder (city report)" if builder_printed else None,
                "city_reported_role": "Owner/Builder" if builder.casefold() == "owner/builder" else None,
                "active_permit_report_sha256": report_hash,
            },
        )

    @staticmethod
    def _new_build_kind(kind: str, description: str) -> tuple[str | None, int | None]:
        text = description.casefold()
        if kind == "Single-Family Dwelling" and re.match(r"^sfd\b", text):
            return "SINGLE_FAMILY", 1
        if kind == "Townhome Unit" and re.search(r"\bunit\s+\d", text):
            return "MULTIFAMILY", 1
        if kind == "Multi-Family Dwelling" and re.search(r"\bphase\s+1\s+of\b.*\bmulti[- ]?family project\b", text):
            return "MULTIFAMILY", None
        if kind == "Commercial New Construction":
            units = re.search(r"\bbuilding\s+w/\s*(\d+) residential units\b", text)
            if "mixed use" in text and units:
                return "MULTIFAMILY", int(units[1])
            if re.search(r"\b(?:restaurant building shell|energy center|concession building|new lds meetinghouse)\b", text):
                return "COMMERCIAL", None
        return None, None

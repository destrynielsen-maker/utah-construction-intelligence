from __future__ import annotations

import re
from calendar import month_name, monthrange
from collections import Counter
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from io import BytesIO
from urllib.parse import urlsplit

from bs4 import BeautifulSoup
import pdfplumber

from .base import CollectionResult, new_session
from ..models import Permit


_NAME = re.compile(
    r"(20\d{2})\s+(\d{2})\s+([A-Za-z]+)\s+\1 Springville Building Permits monthly report\.pdf", re.I
)
_ID = re.compile(r"[A-Za-z0-9_-]{20,80}")
_NUMBER = re.compile(r"\d{2}-\d{2,}")
_AMOUNT = re.compile(r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{2})?")
_CATEGORY_END = ("Contractor", "Address", "Valuation", "Permit", "#")
_CATEGORIES = {
    "Residential-New Single Family": "SINGLE_FAMILY",
    "Residential-New Multi Family": "MULTIFAMILY",
    "New Commercial": "COMMERCIAL",
}


@dataclass
class SpringvilleReport:
    records: list[Permit]
    reported_count: int
    held: dict[str, str]


SOURCE_KIND = "springville_issued_report"


class SpringvilleIssuedCollector:
    name = "Springville issued permit reports"
    issuing_authority = "Springville"
    SCOPE_ID = "springville-three-monthly-issued-reports-v1"
    landing_url = "https://www.springvilleutah.gov/community-development/building-division/"
    required_coverage_metadata = ("report_periods",)
    # The city's List of Issued Building Permits opens a public directory with
    # separate permit and business-license collections.
    archive_id = "1WQaR5kMzKaLr_wSe9O0hqwokCJv8PVXD"

    def collect(self, session=None, *, today: date | None = None) -> CollectionResult:
        session = session or new_session()
        current_month = (today or date.today()).replace(day=1)
        archive = self._folder(session, self.archive_id)
        if "Building Permits" not in archive:
            raise RuntimeError("Springville's public Drive no longer lists the Building Permits folder")
        years = self._folder(session, archive["Building Permits"])
        listed = {}
        for year in (current_month.year, current_month.year - 1):
            if folder_id := years.get(str(year)):
                listed.update(self.list_reports(self._folder(session, folder_id), current_month, year))
            if len(listed) >= 3:
                break
        periods = sorted(listed, reverse=True)[:3]
        if len(periods) != 3 or any(
            (newer.year - older.year) * 12 + newer.month - older.month != 1
            for newer, older in zip(periods, periods[1:])
        ):
            raise RuntimeError("Springville's latest three report months are missing or nonconsecutive")

        permits = {}
        seen = set()
        summaries = []
        report_periods = []
        for period in periods:
            file_id = listed[period]
            response = session.get("https://drive.google.com/uc", params={"export": "download", "id": file_id}, timeout=18)
            response.raise_for_status()
            if urlsplit(response.url).hostname not in {"drive.google.com", "drive.usercontent.google.com"}:
                raise RuntimeError("Springville's Google Drive report redirected outside its public file host")
            content = response.content
            if len(content) > 2_000_000 or not content.startswith(b"%PDF"):
                raise RuntimeError("Springville's public folder did not return a valid permit PDF")
            url = f"https://drive.google.com/file/d/{file_id}/view"
            report = self.parse_report(content, url, period)
            numbers = {permit.permit_number for permit in report.records} | report.held.keys()
            if duplicates := numbers & seen:
                raise RuntimeError(f"Springville repeats permit numbers across reports: {', '.join(sorted(duplicates))}")
            seen.update(numbers)
            for permit in report.records:
                permits[permit.key] = permit
            summaries.append(f"{period:%B %Y}: {report.reported_count} permit rows, "
                             f"{len(report.records)} accepted, {len(report.held)} held")
            report_periods.append({
                "month": period.strftime("%Y-%m"), "rows": report.reported_count,
                "accepted": len(report.records), "source_url": url, "pdf_sha256": sha256(content).hexdigest(),
                "held": report.held,
            })
        if not permits:
            raise RuntimeError("Springville reported no usable numbered permits within the three-month scope")
        latest, earliest = periods[0], periods[-1]
        last_day = latest.replace(day=monthrange(latest.year, latest.month)[1])
        return CollectionResult(
            self.name, list(permits.values()), self.landing_url,
            "Springville City issued permits verified by month. " + "; ".join(summaries)
            + ". The city reports permit numbers, addresses, contractor names and valuations without an issue day.",
            scope_id=self.SCOPE_ID,
            coverage_metadata={
                "report_scope": "Three published monthly issued permit reports",
                "requested_coverage_start": earliest.isoformat(), "requested_coverage_end": last_day.isoformat(),
                "coverage_is_partial": True,
                "coverage_scope_note": "The city's reports verify the issuance month for individual permit numbers.",
                "coverage_next_step": "Find an official register with the issue day for each permit.",
                "raw_source_rows": sum(report["rows"] for report in report_periods),
                "source_review_count": sum(len(report["held"]) for report in report_periods),
                "report_periods": report_periods,
            },
        )

    @staticmethod
    def _folder(session, folder_id: str) -> dict[str, str]:
        response = session.get(f"https://drive.google.com/drive/folders/{folder_id}", timeout=18)
        response.raise_for_status()
        if urlsplit(response.url).hostname != "drive.google.com":
            raise RuntimeError("Springville's public Drive folder is unavailable")
        return SpringvilleIssuedCollector.folder_entries(response.text)

    @staticmethod
    def folder_entries(html: str) -> dict[str, str]:
        entries = {}
        for row in BeautifulSoup(html, "html.parser").select('tr[role="row"][data-id]'):
            file_id = row["data-id"]
            first = row.select_one("td")
            name = first.select_one("[data-tooltip] > span") if first else None
            if not name or not _ID.fullmatch(file_id):
                continue
            title = " ".join(name.stripped_strings)
            if entries.setdefault(title, file_id) != file_id:
                raise RuntimeError(f"Springville's public Drive lists duplicate titles for {title}")
        return entries

    @staticmethod
    def list_reports(entries: dict[str, str], current_month: date, year: int) -> dict[date, str]:
        reports = {}
        for name, file_id in entries.items():
            if not (match := _NAME.fullmatch(name)):
                continue
            report_year, month, printed_month = int(match[1]), int(match[2]), match[3]
            if not 1 <= month <= 12 or report_year != year or month_name[month].casefold() != printed_month.casefold():
                raise RuntimeError("Springville report name does not identify a consistent month")
            period = date(report_year, month, 1)
            if period < current_month and reports.setdefault(period, file_id) != file_id:
                raise RuntimeError(f"Springville lists multiple files for {period:%B %Y}")
        return reports

    @classmethod
    def parse_report(cls, content: bytes, url: str, period: date) -> SpringvilleReport:
        with pdfplumber.open(BytesIO(content)) as pdf:
            lines = [(page.page_number, row) for page in pdf.pages for row in cls._page_lines(page)]
        return cls.parse_lines(lines, url, period, sha256(content).hexdigest())

    @staticmethod
    def _page_lines(page):
        words_by_line = []
        for word in sorted(page.extract_words(), key=lambda word: (word["top"], word["x0"])):
            if not words_by_line or word["top"] - words_by_line[-1][0]["top"] > 1.5:
                words_by_line.append([])
            words_by_line[-1].append(word)
        return [[(word["text"], word["x0"]) for word in sorted(line, key=lambda word: word["x0"])]
                for line in words_by_line]

    @classmethod
    def parse_lines(cls, lines, url: str, period: date, digest: str) -> SpringvilleReport:
        title = "Springville City Building Permits"
        month = f"{period:%B %Y}"
        text = [" ".join(word for word, _ in row) for _, row in lines]
        if title not in text[:5] or month not in text[:5]:
            raise RuntimeError("Springville report does not confirm the city and reporting month")
        totals = [int(match[1]) for line in text if (match := re.search(r"Total Permits Issued:\s*(\d+)\s*$", line))]
        body = [row for _, row in lines if _NUMBER.fullmatch(row[-1][0])]
        if len(totals) != 1 or totals[0] != len(body):
            raise RuntimeError(f"Springville permit count did not reconcile ({len(body)} rows versus {totals})")
        if not body:
            return SpringvilleReport([], 0, {})
        # The actual words begin at the spreadsheet columns' left edges.
        # Heading text is centered and cannot identify a left-aligned boundary.
        contractor_cut = cls._column_cut(body, 185, 211)
        address_cut = cls._column_cut(body, 310, 340)
        if not 125 <= address_cut - contractor_cut <= 130:
            raise RuntimeError("Springville permit report column spacing changed")

        permits = {}
        held = {}
        numbers = set()
        category = None
        for page, row in lines:
            words = [word for word, _ in row]
            if tuple(words[-5:]) == _CATEGORY_END:
                category = " ".join(words[:-5]).replace("–", "-").replace("—", "-")
                continue
            if not _NUMBER.fullmatch(words[-1]):
                continue
            number = words[-1]
            if number in numbers:
                raise RuntimeError(f"Springville repeats permit number {number} within a report")
            numbers.add(number)
            if not category or not words[0].isdecimal() or not _AMOUNT.fullmatch(words[-2]):
                raise RuntimeError(f"Springville permit {number} has an ambiguous row")
            cells = row[1:-2]
            contractor = " ".join(word for word, x in cells if contractor_cut <= x < address_cut)
            address = " ".join(word for word, x in cells if x >= address_cut and word != "$")
            if not re.match(r"\d+[A-Za-z]?\s+\S", address):
                held[number] = f"Printed contractor and site address overlap on page {page}"
                continue
            if re.fullmatch(r"owner[ /-]*builder|N/?A|-", contractor, re.I):
                contractor = ""
            issued_month = period.strftime("%Y-%m")
            qualification = _CATEGORIES.get(category)
            permits[number] = Permit(
                "UT", cls.issuing_authority, number, "", category, address,
                "Springville City monthly issued building permit report", f"{url}#page={page}",
                contractor=contractor or None, status="Issued",
                valuation=float(words[-2].replace(",", "")), classification=qualification or "OTHER",
                new_construction_confidence="HIGH" if qualification else "LOW", qualifies=qualification is not None,
                raw={
                    "date_semantics": "permit_issued_month", "issued_month": issued_month,
                    "publication_scope": "month_only", "lead_stage": "PERMITTED",
                    "source_kind": SOURCE_KIND, "source_file_sha256": digest,
                    "contractor_role": "Contractor (city report)" if contractor else None,
                    "springville_new_building_category": qualification,
                },
            )
        return SpringvilleReport(list(permits.values()), totals[0], held)

    @staticmethod
    def _column_cut(rows, low: float, high: float) -> float:
        counts = Counter(round(x) for row in rows for _, x in row if low <= x <= high)
        if not counts:
            raise RuntimeError("Springville's tabular columns were not found")
        return counts.most_common(1)[0][0] - 1.5

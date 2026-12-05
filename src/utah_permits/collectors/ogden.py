from __future__ import annotations

from calendar import month_abbr
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import re
import subprocess
from urllib.parse import urlencode, urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup

from .base import CollectionResult, new_session
from ..models import Permit
from ..public_contract import mountain_date


_MONTHS = {name.lower(): index for index, name in enumerate(month_abbr) if name}
_NUMBER = re.compile(r"\bPermit No\.\s*([A-Z]+\d+-20\d{2})")
_DATE = re.compile(r"\bIssue Date:\s*(\d{1,2}/\d{1,2}/20\d{2})")
_EXPIRATION = re.compile(r"\bExpiration Date:\s*(\d{1,2}/\d{1,2}/20\d{2})")
_STATUS = re.compile(r"\bPermit Status:\s*([^\r\n]+)")
_ISSUED_STATUSES = {"issued", "completed", "finaled"}
_FIELDS = {"Subdivision": "subdivision", "Lot #": "lot"}


class OgdenCollector:
    name = "Ogden"
    SCOPE_ID = "city-recorder-linked-monthly-building-permits-90d-v2"
    interval_hours = 48
    landing_url = "https://www.ogdencity.gov/1944/Building-Permits?bidId="

    def collect(self, session=None, *, today: date | None = None) -> CollectionResult:
        session = session or new_session()
        today = today or mountain_date(datetime.now(timezone.utc))
        index = session.get(self.landing_url, timeout=18)
        index.raise_for_status()
        reports, unlinked = self.recent_reports(index.text, index.url, today)
        rows = {}
        notes = []
        conflicts = set()
        periods = []
        for month, url in reports:
            report_text, digest = self._read_report(session, url)
            permits, counts = self.reconcile_report(report_text, url, month, today)
            if not permits:
                raise RuntimeError(f"Ogden's {month:%B %Y} report yielded no confirmed issued permits")
            notes.append(
                f"{month:%B %Y}: {counts['pages']} PDF pages, {counts['forms']} readable permit forms, "
                f"{len(permits)} unique issued permits, {counts['nonissued']} nonissued forms excluded, "
                f"{counts['out_of_period']} outside the report month or after the collection date, "
                f"{counts['duplicates']} repeated forms, {counts['review']} held for review, "
                f"{counts['continuations']} continuation or unclassified text pages, and "
                f"{counts['image_only']} pages without extractable text."
            )
            for permit in permits:
                permit.raw["source_file_sha256"] = digest
                previous = rows.setdefault(permit.key, permit)
                if previous.issued_date != permit.issued_date:
                    conflicts.add(permit.key)
            if counts["review"]:
                conflicts.add(month.isoformat())
            periods.append({"month": month.isoformat(), "pdf_sha256": digest, "source_url": url,
                            "unique_issued": len(permits), **counts})
        if unlinked:
            notes.append("Months without a linked edition: " + ", ".join(f"{month:%B %Y}" for month in unlinked) + ".")
        notes.append("Coverage is limited to readable forms in the linked editions. Publication dates and an independent monthly permit total are unavailable.")
        return CollectionResult(
            self.name, list(rows.values()), self.landing_url, " ".join(notes),
            scope_id=self.SCOPE_ID,
            issuance_error=("Ogden report forms need review: " + ", ".join(sorted(conflicts))) if conflicts else None,
            coverage_metadata={
                "report_scope": "Readable City Recorder forms from recent linked monthly editions",
                "requested_coverage_start": (today - timedelta(days=90)).isoformat(),
                "requested_coverage_end": today.isoformat(),
                "coverage_scope_note": (
                    "Individual readable forms are verified. Unlinked months and image-only pages leave the full window incomplete."
                ),
                "coverage_is_partial": bool(unlinked or any(period.get("image_only") for period in periods)),
                "coverage_next_step": "Check the next linked editions and verify issue dates and official IDs on scanned forms.",
                "raw_source_rows": sum(period.get("forms", 0) for period in periods),
                "duplicate_or_child_rows": sum(period.get("duplicates", 0) for period in periods),
                "source_review_count": sum(period.get("review", 0) for period in periods),
                "report_periods": periods,
            },
        )

    @staticmethod
    def _read_report(session, url: str) -> tuple[str, str]:
        with session.get(url, timeout=(10, 35), stream=True) as report:
            report.raise_for_status()
            pdf = bytearray()
            for chunk in report.iter_content(chunk_size=128 * 1024):
                pdf.extend(chunk)
                if len(pdf) > 65 * 1024 * 1024:
                    raise RuntimeError("Ogden monthly report exceeds the 65 MB download limit")
        if not pdf.startswith(b"%PDF"):
            raise RuntimeError("Ogden monthly report did not return a PDF")
        content = subprocess.run(
            ["pdftotext", "-layout", "-", "-"], input=bytes(pdf), capture_output=True, check=True, timeout=45,
        ).stdout.decode("utf-8")
        return content, sha256(pdf).hexdigest()

    @classmethod
    def latest_report(cls, html: str, base_url: str, today: date) -> tuple[date, str]:
        return max(cls._linked_reports(html, base_url, today))

    @classmethod
    def recent_reports(cls, html: str, base_url: str, today: date) -> tuple[list[tuple[date, str]], list[date]]:
        month = (today - timedelta(days=90)).replace(day=1)
        expected = set()
        while month <= today:
            expected.add(month)
            month = (month.replace(day=28) + timedelta(days=4)).replace(day=1)
        reports = sorted({(month, url) for month, url in cls._linked_reports(html, base_url, today) if month in expected})
        reported_months = {month for month, _ in reports}
        if not reports or len(reported_months) != len(reports):
            raise RuntimeError("Ogden City Recorder page did not identify an unambiguous recent permit report")
        return reports, sorted(expected - reported_months)

    @staticmethod
    def _linked_reports(html: str, base_url: str, today: date) -> list[tuple[date, str]]:
        reports = []
        for anchor in BeautifulSoup(html, "html.parser").select("a[href]"):
            month = _MONTHS.get(anchor.get_text(" ", strip=True).lower())
            url = urlsplit(urljoin(base_url, anchor["href"]))
            year = re.search(r"(?<!\d)20\d{2}(?!\d)", url.path)
            if month and year and url.scheme == "https" and url.hostname in {"ogdencity.gov", "www.ogdencity.gov", "www.ogdencity.com"} and re.match(r"/DocumentCenter/View/\d+", url.path, re.I):
                report_month = date(int(year[0]), month, 1)
                if report_month <= today:
                    reports.append((report_month, urlunsplit(url._replace(query=url.query or urlencode({"bidId": ""}), fragment=""))))
        if not reports:
            raise RuntimeError("Ogden City Recorder page did not list a dated monthly permit report")
        return reports

    @classmethod
    def parse_report(cls, text: str, url: str, month: date, today: date) -> list[Permit]:
        return cls.reconcile_report(text, url, month, today)[0]

    @classmethod
    def reconcile_report(cls, text: str, url: str, month: date, today: date) -> tuple[list[Permit], Counter]:
        rows = {}
        ambiguous = set()
        # pdftotext ends each page, including the last one, with a form feed.
        pages = text.removesuffix("\f").split("\f")
        counts = Counter(pages=len(pages))
        for page_number, page in enumerate(pages, 1):
            number, issued, status = _NUMBER.search(page), _DATE.search(page), _STATUS.search(page)
            if not number:
                if issued or status:
                    counts["review"] += 1
                else:
                    counts["continuations" if page.strip() else "image_only"] += 1
                continue
            counts["forms"] += 1
            if status and status[1].strip().lower() not in _ISSUED_STATUSES:
                counts["nonissued"] += 1
                continue
            if not status or not issued:
                counts["review"] += 1
                continue
            try:
                issue = datetime.strptime(issued[1], "%m/%d/%Y").date()
            except ValueError:
                counts["review"] += 1
                continue
            if issue.replace(day=1) != month or issue > today:
                counts["out_of_period"] += 1
                continue
            fields = {}
            for label, key in _FIELDS.items():
                match = re.search(rf"\b{re.escape(label)}:\s*([^\r\n]*)", page)
                value = match[1].strip() if match else ""
                if value:
                    fields[key] = value
            address = re.search(r"(?m)^\s*Location Address[ \t]+Parcel Number[^\n]*\n[ \t]*(\S.*)$", page)
            location = re.split(r"\s{2,}", address[1].strip()) if address else []
            kind = cls._line_value(page, "Permit Type")
            work = cls._line_value(page, "Work Classification")
            description = cls._line_value(page, "Description")
            contractor = cls._general_contractor(page)
            square_feet = cls._amount(page, "Total Sq Feet")
            construction_type = cls._line_value(page, "Construction Type")
            expiration = _EXPIRATION.search(page)
            expiration_date = None
            if expiration:
                try:
                    expiration_date = datetime.strptime(expiration[1], "%m/%d/%Y").date().isoformat()
                except ValueError:
                    pass
            permit = Permit(
                "UT", cls.name, number[1], issue.isoformat(), kind or "Building permit",
                location[0].replace(" ,", ",") if location else "", "Ogden City Recorder",
                f"{url}#page={page_number}", project_name=description,
                contractor=contractor, apn=location[1] if len(location) > 1 else None,
                area=f"{square_feet:,.0f} sq ft" if square_feet is not None else None,
                status=status[1].strip(), valuation=cls._amount(page, "Valuation"),
                raw={"lead_stage": "PERMITTED", "date_semantics": "permit_issued_date",
                     "work_classification": work, "description": description,
                     "agency_report_month": month.isoformat(), "construction_type": construction_type,
                     "contractor_role": "General contractor" if contractor else None,
                     "square_feet": square_feet, "expiration_date": expiration_date, **fields},
            )
            previous = rows.setdefault(permit.key, permit)
            if previous is not permit:
                counts["duplicates"] += 1
                if (previous.issued_date, previous.address, previous.status) != (permit.issued_date, permit.address, permit.status):
                    ambiguous.add(permit.key)
        counts["review"] += len(ambiguous)
        return [permit for key, permit in rows.items() if key not in ambiguous], counts

    @staticmethod
    def _line_value(page: str, label: str) -> str | None:
        match = re.search(rf"\b{re.escape(label)}:[ \t]*(\S[^\r\n]*)", page)
        return re.split(r"[ \t]{2,}", match[1].strip(), maxsplit=1)[0] if match else None

    @staticmethod
    def _amount(page: str, label: str) -> float | None:
        match = re.search(rf"\b{re.escape(label)}:[ \t]*\$?([\d,]+(?:\.\d+)?)", page)
        return float(match[1].replace(",", "")) if match else None

    @staticmethod
    def _general_contractor(page: str) -> str | None:
        contacts = page.partition("Contacts")[2].partition("Description:")[0].splitlines()
        companies = {}
        for index, line in enumerate(contacts):
            for role in re.finditer(r"\bGeneral Contractor\b", line):
                # Each half-page contains independent contact cards.
                column = 58 if role.start() >= 91 else 0
                before = line[column:role.start()]
                if before.strip():
                    candidate = re.split(r"\s{2,}", before.strip())[-1]
                elif index + 1 < len(contacts):
                    candidate = re.split(r"\s{2,}", contacts[index + 1][column:].strip())[0]
                else:
                    continue
                if candidate and not re.search(r"\d|@|\b(?:Applicant|Owner|Contractor)\b", candidate, re.I):
                    companies[re.sub(r"[^a-z0-9]", "", candidate.lower())] = candidate.rstrip(",")
        return next(iter(companies.values())) if len(companies) == 1 else None

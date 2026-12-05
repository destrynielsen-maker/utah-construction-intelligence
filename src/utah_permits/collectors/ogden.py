from __future__ import annotations

from calendar import month_abbr
from datetime import date, datetime
import re
import subprocess
from urllib.parse import urlencode, urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup

from .base import CollectionResult, new_session
from ..models import Permit


_MONTHS = {name.lower(): index for index, name in enumerate(month_abbr) if name}
_NUMBER = re.compile(r"\bPermit No\.\s*([A-Z]+\d+-20\d{2})")
_DATE = re.compile(r"\bIssue Date:\s*(\d{1,2}/\d{1,2}/20\d{2})")
_STATUS = re.compile(r"\bPermit Status:\s*([^\r\n]+)")
_FIELDS = {"Subdivision": "subdivision", "Lot #": "lot"}


class OgdenCollector:
    name = "Ogden"
    SCOPE_ID = "city-recorder-monthly-building-permits-v1"
    interval_hours = 48
    landing_url = "https://www.ogdencity.gov/1944/Building-Permits?bidId="

    def collect(self, session=None, *, today: date | None = None) -> CollectionResult:
        session = session or new_session()
        today = today or date.today()
        index = session.get(self.landing_url, timeout=18)
        index.raise_for_status()
        month, url = self.latest_report(index.text, index.url, today)
        with session.get(url, timeout=(10, 35), stream=True) as report:
            report.raise_for_status()
            pdf = bytearray()
            for chunk in report.iter_content(chunk_size=128 * 1024):
                pdf.extend(chunk)
                if len(pdf) > 65 * 1024 * 1024:
                    raise RuntimeError("Ogden monthly report exceeds the 65 MB download limit")
        if not pdf.startswith(b"%PDF"):
            raise RuntimeError("Ogden monthly report did not return a PDF")
        text = subprocess.run(
            ["pdftotext", "-layout", "-", "-"], input=bytes(pdf), capture_output=True, check=True, timeout=45,
        ).stdout.decode("utf-8")
        rows = self.parse_report(text, url, month, today)
        if not rows:
            raise RuntimeError("Ogden monthly report yielded no confirmed issued permits")
        return CollectionResult(
            self.name, rows, self.landing_url,
            f"City Recorder permit forms for {month:%B %Y}. Issued and completed records only.",
            scope_id=self.SCOPE_ID,
        )

    @classmethod
    def latest_report(cls, html: str, base_url: str, today: date) -> tuple[date, str]:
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
        return max(reports)

    @classmethod
    def parse_report(cls, text: str, url: str, month: date, today: date) -> list[Permit]:
        rows = {}
        for page_number, page in enumerate(text.split("\f"), 1):
            number, issued, status = _NUMBER.search(page), _DATE.search(page), _STATUS.search(page)
            if not number or not issued or not status or status[1].strip().lower() not in {"issued", "completed", "finaled"}:
                continue
            issue = datetime.strptime(issued[1], "%m/%d/%Y").date()
            if issue.replace(day=1) != month or issue > today:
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
                     "square_feet": square_feet, **fields},
            )
            rows.setdefault(permit.key, permit)
        return list(rows.values())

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

from __future__ import annotations

from calendar import month_name, monthrange
from datetime import date, datetime
import io
import re
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup
import pdfplumber

from .base import CollectionResult, new_session
from .orem import OremCollector
from ..models import Permit


_MONTHS = {month.lower(): i for i, month in enumerate(month_name) if month}
_REPORT = re.compile(r"Building Permits Issued\s*-\s*([A-Z]+) (20\d{2})\s*\(PDF\)", re.I)
_COLUMNS = ("Permit #", "Permit Type", "Date Permitted", "Address", "Case Description",
            "Owner", "Contractor", "Phone Number", "Valuation", "Parcel")
_ROW = re.compile(r"[A-Z]+\s?\d{2,4}-\d{2,7}")
_DATE = re.compile(r"\d{1,2}/\d{1,2}/20\d{2}")
_VA_CLINIC = ("https://www.va.gov/salt-lake-city-health-care/news-releases/"
              "va-salt-lake-city-breaks-ground-on-new-south-salt-lake-clinic/")


class SouthSaltLakeCollector:
    name = "South Salt Lake"
    SCOPE_ID = "city-monthly-issued-reports-v1"
    interval_hours = 24
    landing_url = "https://sslc.gov/Archive.aspx?AMID=44"

    def collect(self, session=None, *, today: date | None = None) -> CollectionResult:
        session = session or new_session()
        today = today or date.today()
        index = session.get(self.landing_url, timeout=18)
        index.raise_for_status()
        reports = self.report_links(index.text, index.url, today)
        if not reports:
            raise RuntimeError("South Salt Lake did not list a dated monthly permit report")
        rows = {}
        for month, url in reports[:3]:
            report = session.get(url, timeout=18)
            report.raise_for_status()
            parsed_url = urlsplit(report.url)
            if parsed_url.scheme != "https" or parsed_url.hostname not in {"sslc.gov", "www.sslc.gov"}:
                raise RuntimeError("South Salt Lake permit file redirected outside the city's site")
            if len(report.content) > 2_000_000 or not report.content.startswith(b"%PDF"):
                raise RuntimeError("South Salt Lake did not return a usable permit PDF")
            for row in self.parse_report(report.content, report.url, month):
                rows.setdefault(row.key, row)
        return CollectionResult(
            self.name, list(rows.values()), self.landing_url,
            f"Three latest city-issued permit reports, through {reports[0][0]:%B %Y}.",
            scope_id=self.SCOPE_ID,
        )

    @classmethod
    def report_links(cls, html: str, base_url: str, today: date) -> list[tuple[date, str]]:
        reports = {}
        for anchor in BeautifulSoup(html, "html.parser").select("a[href]"):
            match = _REPORT.fullmatch(" ".join(anchor.stripped_strings))
            target = urljoin(base_url, anchor["href"])
            url = urlsplit(target)
            if not match or url.scheme != "https" or url.hostname not in {"sslc.gov", "www.sslc.gov"}:
                continue
            month = _MONTHS.get(match[1].lower())
            if not month:
                continue
            year = int(match[2])
            closing_day = date(year, month, monthrange(year, month)[1])
            if closing_day <= today:
                reports.setdefault(closing_day, target)
        return sorted(reports.items(), reverse=True)

    @classmethod
    def parse_report(cls, content: bytes, url: str, closing_day: date) -> list[Permit]:
        rows = []
        reported_total = None
        saw_period = False
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            for page_number, page in enumerate(pdf.pages, 1):
                columns = None
                row = None
                for line in OremCollector._group_lines(page.extract_words()):
                    words = " ".join(w["text"] for w in line)
                    if period := re.search(r"Permit Report (\d+/\d+/20\d{2})\s*-\s*(\d+/\d+/20\d{2})", words):
                        bounds = tuple(datetime.strptime(v, "%m/%d/%Y").date() for v in period.groups())
                        if bounds != (closing_day.replace(day=1), closing_day):
                            raise RuntimeError("South Salt Lake archive date and printed report period differ")
                        saw_period = True
                    if words == " ".join(_COLUMNS):
                        columns = [line[sum(len(label.split()) for label in _COLUMNS[:i])]["x0"] - 2
                                   for i in range(len(_COLUMNS))]
                        continue
                    if total := re.search(r"Total # Of Permits:\s*(\d+)", words, re.I):
                        reported_total = int(total[1])
                        break
                    if columns is None:
                        continue
                    values = [OremCollector._segment(line, start, end)
                              for start, end in zip(columns, columns[1:] + [None])]
                    if _ROW.fullmatch(values[0]) and _DATE.fullmatch(values[2]):
                        row = values
                        rows.append((page_number, row))
                    elif row and not any(values[:3]):
                        for i in (3, 4, 6):
                            if values[i]:
                                row[i] = f"{row[i]} {values[i]}".strip()
        if not saw_period or reported_total != len(rows) or len({cells[0] for _, cells in rows}) != len(rows):
            raise RuntimeError(f"South Salt Lake permit table failed reconciliation ({len(rows)} rows, {reported_total} reported)")
        permits = []
        for page, cells in rows:
            number, kind, raw_date, address, description, _, contractor, _, valuation, parcel = cells
            issued = datetime.strptime(raw_date, "%m/%d/%Y").date()
            if issued.replace(day=1) != closing_day.replace(day=1) or issued > closing_day:
                raise RuntimeError("South Salt Lake report contains an issue date outside its period")
            contractor = contractor or None
            role = "Contractor listed in the city's permit report" if contractor else None
            raw = {"lead_stage": "PERMITTED", "date_semantics": "permit_issued_date",
                   "description": description, "agency_report_month": closing_day.replace(day=1).isoformat()}
            if number == "CBP26-414" and address.startswith("3711 S State St,") and "VA Clinic" in description:
                contractor, role = "Layton Construction", "General contractor identified by the VA"
                raw.update(corroborating_url=_VA_CLINIC, square_feet=112000, work_classification="New medical clinic")
            permits.append(Permit(
                "UT", cls.name, number, issued.isoformat(), kind, address, "South Salt Lake issued permits",
                f"{url}#page={page}", project_name="VA outpatient clinic and parking garage" if raw.get("corroborating_url") else description,
                contractor=contractor, valuation=OremCollector._money(valuation), apn=parcel or None,
                area="112,000 sq ft clinic (VA)" if raw.get("square_feet") else None,
                status="Issued", raw={**raw, "contractor_role": role},
            ))
        return permits

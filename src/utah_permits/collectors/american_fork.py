from __future__ import annotations

import hashlib
import io
import re
from datetime import date
from urllib.parse import unquote, urljoin, urlsplit

import pdfplumber
import requests
from bs4 import BeautifulSoup

from .base import CollectionResult, new_session
from .public_notices import notice_details, notice_links
from ..models import Permit


NOTICE_SCAN_RE = re.compile(
    r"(?P<month>\d{1,2})[.\-/](?P<day>\d{1,3})[.\-/](?P<year>\d{2,4})\s+"
    r"Public\s+Hearing\s*-\s*(?P<title>.+?)"
    r"(?=(?:\d{1,2}[.\-/]\d{1,3}[.\-/]\d{2,4}\s+(?:Public\s+Hearing|Public\s+Notice))"
    r"|(?:Development\s+Review\s+Committee\s+Notices\s*:)"
    r"|(?:Planning\s+Commission\s+Notices\s*:)"
    r"|(?:Board\s+of\s+Adjustment\s+Notices\s*:)"
    r"|(?:Annexation\s+Notices\s*:)"
    r"|$)",
    flags=re.I,
)

DEVELOPMENT_SIGNALS = (
    "annex",
    "business park",
    "development",
    "final plat",
    "plat",
    "rezone",
    "rezoning",
    "site plan",
    "subdivision",
    "townhome",
    "apartment",
    "mixed use",
    "mixed-use",
)
CITY_HOSTS = {"americanfork.gov", "www.americanfork.gov"}
REPORT_LINK = re.compile(r"American Fork City Community Development Active and Pending Projects", re.I)
REPORT_EDITION = re.compile(
    r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December) 20\d{2}(?!\d)", re.I
)


class AmericanForkCollector:
    name = "American Fork"
    SCOPE_ID = "american-fork-active-project-report-v2"
    interval_hours = 24
    landing_url = "https://www.americanfork.gov/1219/Active-and-Pending-Projects"
    report_url = (
        "https://www.americanfork.gov/DocumentCenter/View/18060/"
        "American-Fork-City-Community-Development-Active-and-Pending-Projects"
    )

    def collect(self, session: requests.Session | None = None) -> CollectionResult:
        session = session or new_session()
        note = ""
        try:
            listing = session.get(self.landing_url, timeout=25)
            listing.raise_for_status()
        except requests.RequestException as exc:
            report_url = self.report_url
            note = f" City listing unavailable ({type(exc).__name__}). Checked the last known official report."
        else:
            report_url = self.discover_report(listing.text, listing.url)

        response = session.get(report_url, timeout=35)
        response.raise_for_status()
        if not self.official_report_url(response.url):
            raise RuntimeError("The American Fork project report did not resolve to its official city document site")
        permits = self.parse_report_pdf(response.content, response.url)
        if not permits:
            raise RuntimeError("The American Fork project report contained no usable project rows")

        edition_match = REPORT_EDITION.search(unquote(response.headers.get("Content-Disposition", "")))
        edition = edition_match[0] if edition_match else None
        if edition:
            for permit in permits:
                permit.raw["source_edition"] = edition
        latest = max(permit.issued_date for permit in permits)
        inventory = f"{edition} city project inventory" if edition else "City project inventory"
        return CollectionResult(
            self.name, permits, response.url,
            f"{inventory} lists {len(permits)} applications and construction-status records. "
            f"Latest reported project activity {latest}. The inventory gives project statuses and dates. "
            "Individual permit issuance is unverified." + note,
            scope_id=self.SCOPE_ID,
            coverage_metadata={
                "report_scope": "City active and pending project inventory",
                "coverage_scope_note": "City inventory checks application, review and construction status.",
                "report_periods": [{"edition": edition, "latest_project_activity": latest,
                                    "source_url": response.url}],
            },
        )

    @staticmethod
    def official_report_url(url: str) -> bool:
        target = urlsplit(url)
        return (target.scheme == "https" and target.hostname in CITY_HOSTS
                and not (target.username or target.password)
                and re.fullmatch(r"/DocumentCenter/View/\d+(?:/[^/]+)?", target.path, re.I) is not None)

    @classmethod
    def discover_report(cls, html: str, page_url: str) -> str:
        page = urlsplit(page_url)
        if page.scheme != "https" or page.hostname not in CITY_HOSTS:
            raise RuntimeError("The American Fork project inventory listing left the official city site")
        soup = BeautifulSoup(html, "html.parser")
        reports = {urljoin(page_url, anchor["href"]) for anchor in soup.find_all("a", href=True)
                   if REPORT_LINK.fullmatch(anchor.get_text(" ", strip=True))}
        reports = {url for url in reports if cls.official_report_url(url)}
        if len(reports) != 1:
            raise RuntimeError("The city project inventory listing did not identify one official report")
        return reports.pop()

    @classmethod
    def parse_report_pdf(cls, content: bytes, source_url: str) -> list[Permit]:
        if not content.startswith(b"%PDF"):
            raise ValueError("American Fork active-project source is not a PDF")

        rows: list[list[str | None]] = []
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            for page in pdf.pages:
                for table in page.extract_tables() or []:
                    rows.extend(table)
        return cls.parse_report_rows(rows, source_url)

    @classmethod
    def parse_report_rows(
        cls,
        rows: list[list[str | None]],
        source_url: str,
    ) -> list[Permit]:
        permits: list[Permit] = []
        seen: set[str] = set()

        for row in rows:
            cells = [cls._clean_cell(value) for value in row]
            if len(cells) < 5:
                continue
            if cells[0].lower() == "project" or cells[1].lower() == "location":
                continue

            project, location, permit_type, status, date_text = cells[:5]
            if not project or not permit_type or not status:
                continue
            activity_date = cls._parse_date(date_text)
            if not activity_date:
                continue

            stage = cls._stage(status)
            if not stage:
                continue
            expired = "permit expired" in date_text.casefold()
            date_semantics = "reported_permit_expiration_date" if expired else cls._date_semantics(stage)

            digest = hashlib.sha1(
                f"{project}|{location}|{permit_type}|{activity_date}".lower().encode("utf-8")
            ).hexdigest()[:12].upper()
            permit_number = f"AF-PROJ-{digest}"
            if permit_number in seen:
                continue
            seen.add(permit_number)

            permits.append(
                Permit(
                    state="UT",
                    jurisdiction=cls.name,
                    permit_number=permit_number,
                    issued_date=activity_date,
                    permit_type=permit_type,
                    address=location,
                    project_name=project,
                    status=status,
                    source_name="American Fork Community Development Active and Pending Projects",
                    source_url=source_url,
                    raw={
                        "lead_stage": stage,
                        "date_semantics": date_semantics,
                        "report_status": status,
                        "report_date_text": date_text,
                        "description": f"The city lists {status} and reports that the permit expired on {activity_date}." if expired else None,
                        "report_permit_type": permit_type,
                    },
                )
            )

        return permits

    @staticmethod
    def _clean_cell(value: str | None) -> str:
        return re.sub(r"\s+", " ", value or "").strip()

    @staticmethod
    def _parse_date(value: str) -> str | None:
        match = re.search(r"(?P<m>\d{1,2})[-/](?P<d>\d{1,2})[-/](?P<y>\d{2,4})", value)
        if not match:
            return None
        year = int(match.group("y"))
        if year < 100:
            year += 2000
        try:
            return date(year, int(match.group("m")), int(match.group("d"))).isoformat()
        except ValueError:
            return None

    @staticmethod
    def _stage(status: str) -> str | None:
        normalized = status.lower()
        if "permit expired" in normalized or "completed" in normalized:
            return None
        if "under construction" in normalized:
            return "CONSTRUCTION"
        if "application under review" in normalized:
            return "PERMIT_REVIEW"
        if "application approved" in normalized or "pending pickup" in normalized:
            return "READY_TO_ISSUE"
        return None

    @staticmethod
    def _date_semantics(stage: str) -> str:
        return {
            "CONSTRUCTION": "construction_status_date",
            "PERMIT_REVIEW": "application_received_date",
            "READY_TO_ISSUE": "application_approved_date",
        }.get(stage, "source_activity_date")


class AmericanForkNoticesCollector:
    name = "American Fork public notices"
    issuing_authority = "American Fork"
    SCOPE_ID = "american-fork-planning-notices-v2"
    interval_hours = 12
    notices_url = "https://www.americanfork.gov/1128/Public-Meetings-Notices"
    public_body_url = "https://www.utah.gov/pmn/sitemap/publicbody/183.html"

    def collect(self, session: requests.Session | None = None) -> CollectionResult:
        session = session or new_session()
        city_notices = []
        state_notices = []
        notes = []
        try:
            response = session.get(self.notices_url, timeout=25)
            response.raise_for_status()
            city_notices = self.parse_notices_html(response.text, response.url)
        except requests.RequestException as exc:
            notes.append(f"City notices page unavailable ({type(exc).__name__}).")

        try:
            response = session.get(self.public_body_url, timeout=25)
            response.raise_for_status()
        except requests.RequestException as exc:
            notes.append(f"State planning notices index unavailable ({type(exc).__name__}).")
        else:
            urls = notice_links(response.text, response.url, r"planning commission.*public notice")[:3]
            for url in urls:
                try:
                    notice = session.get(url, timeout=20)
                    notice.raise_for_status()
                    state_notices.extend(self.parse_pmn_notice(notice.text, notice.url))
                except requests.RequestException as exc:
                    notes.append(f"State planning notice unavailable ({type(exc).__name__}).")

        by_key = {permit.key: permit for permit in [*city_notices, *state_notices]}
        permits = sorted(
            by_key.values(),
            key=lambda p: (p.issued_date, p.project_name or "", p.address),
            reverse=True,
        )
        if not permits:
            detail = "; ".join(notes) or "no records parsed"
            raise RuntimeError(f"American Fork sources returned no usable planning notices: {detail}")

        newest = permits[0].issued_date
        note = (
            f"Official development hearings: {len(city_notices)} from the city and {len(state_notices)} "
            f"from Utah's Public Notice site. Latest scheduled hearing {newest}. Individual permit issuance is unverified."
        )
        if notes:
            note += " " + " ".join(notes)

        return CollectionResult(
            self.name,
            permits,
            self.public_body_url if state_notices else self.notices_url,
            note,
            scope_id=self.SCOPE_ID,
            coverage_metadata={"report_scope": "City and state planning hearing notices"},
        )

    @classmethod
    def parse_pmn_notice(cls, html, url):
        date, text = notice_details(html)
        if not date or 'American Fork City Planning Commission' not in text:
            return []
        permits = []
        pattern = (r'\b(?:proposed|requested) (Zone Change|Rezone|Site Plan|Preliminary Plat|Final Plat|Development Agreement)'
                   r',?\s+known as ([^,\n]+),\s+located at (?:approximately )?([^,\n]+)')
        for kind, project, address in re.findall(pattern, text, re.I):
            key = hashlib.sha1(f'{kind}|{project}|{address}'.lower().encode()).hexdigest()[:12].upper()
            permits.append(Permit(
                state='UT', jurisdiction=cls.issuing_authority, permit_number=f'AF-HEAR-{key}', issued_date=date,
                permit_type='Planning ' + kind, address=address.strip(), project_name=project.strip(),
                status='Planning Commission Public Hearing', source_name='Utah Public Notice - American Fork',
                source_url=url, raw={'lead_stage': 'PLANNING', 'date_semantics': 'scheduled_public_hearing_date'},
            ))
        return permits

    @classmethod
    def parse_notices_html(cls, html: str, source_url: str) -> list[Permit]:
        soup = BeautifulSoup(html, "html.parser")
        body = re.sub(r"\s+", " ", " ".join(soup.stripped_strings)).strip()
        permits: list[Permit] = []
        seen: set[str] = set()

        for match in NOTICE_SCAN_RE.finditer(body):
            title = re.sub(r"\s+", " ", match.group("title")).strip(" -–—")
            lowered = title.lower()
            if not any(signal in lowered for signal in DEVELOPMENT_SIGNALS):
                continue

            year = int(match.group("year"))
            if year < 100:
                year += 2000
            try:
                hearing_date = date(
                    year,
                    int(match.group("month")),
                    int(match.group("day")),
                ).isoformat()
            except ValueError:
                # Fail closed on genuinely invalid City date labels while tolerating
                # harmless zero-padding such as the City's observed "09.016.2026".
                continue

            digest = hashlib.sha1(
                f"{title}|{hearing_date}".lower().encode("utf-8")
            ).hexdigest()[:12].upper()
            permit_number = f"AF-PLAN-{digest}"
            if permit_number in seen:
                continue
            seen.add(permit_number)

            permits.append(
                Permit(
                    state="UT",
                    jurisdiction=cls.issuing_authority,
                    permit_number=permit_number,
                    issued_date=hearing_date,
                    permit_type="Planning Public Hearing",
                    address="",
                    project_name=title,
                    status="Public Hearing",
                    source_name="American Fork Public Meetings & Notices",
                    source_url=source_url,
                    raw={
                        "lead_stage": "PLANNING",
                        "hearing_date": hearing_date,
                        "date_semantics": "scheduled_public_hearing_date",
                    },
                )
            )

        return sorted(permits, key=lambda p: (p.issued_date, p.project_name or ""), reverse=True)

from __future__ import annotations

import csv
import hashlib
import io
import re
from datetime import date, datetime
from urllib.parse import urldefrag, urljoin

import pdfplumber
import requests
from bs4 import BeautifulSoup

from .base import CollectionResult, new_session
from ..models import Permit


DATE_RE = re.compile(r"^\d{1,2}/\d{1,2}/\d{4}$")
AGENDA_DATE_RE = re.compile(r"\b(\d{1,2})\.(\d{1,2})\.(20\d{2})\b")
VALUATION_RE = re.compile(r"(?:^|\s)(\$[\d,]+\.\d{2})$")
ANNUAL_REPORT = re.compile(r"^Building Permits (20\d{2})$", re.I)


class OremCollector:
    name = "Orem"
    SCOPE_ID = "ytd+monthly-permits+active-projects+drc-v2"
    landing_url = "https://orem.gov/buildingsafety/"
    active_projects_page = "https://orem.gov/apb/"
    active_projects_csv = "https://docs.google.com/spreadsheets/d/e/2PACX-1vSZGOL7drAPewGqBm9rRrxUs-CtmzaCR27pmPJoakGPhdJxZ1gVrUGVsbyyrpO-aFNprorxWaz953y9/pub?output=csv"
    public_notices_url = "https://orem.gov/public-notices/"

    def collect(self, session: requests.Session | None = None) -> CollectionResult:
        session = session or new_session()
        permits: list[Permit] = []
        notes: list[str] = []
        successful_sources = 0
        primary_url = self.landing_url
        issuance_error = None
        scope_id = self.SCOPE_ID

        # 1) Orem's latest annual permit report. It is modest in size,
        # has a stable layout, and gives us authoritative permit history while the
        # weekly/project feeds below provide the fresher prospecting signals.
        try:
            pdf_url, monthly_url = self.discover_report_urls(session)
            response = session.get(pdf_url, timeout=60)
            response.raise_for_status()
            issued = self.parse_pdf(response.content, pdf_url)
            if not issued:
                raise RuntimeError("Orem's cumulative permit report contains no readable permit rows")
            primary_url = pdf_url
            latest_issued = max(p.issued_date for p in issued)
            report_year = latest_issued[:4]
            scope_id = f"{self.SCOPE_ID}:{report_year}"
            notes.append(f"{report_year} permit report: {len(issued)} rows through {latest_issued}")
            if monthly_url:
                try:
                    response = session.get(monthly_url, timeout=45)
                    response.raise_for_status()
                    monthly = self.parse_pdf(response.content, monthly_url)
                    if not monthly:
                        raise RuntimeError("Orem's monthly permit report contains no readable permit rows")
                    issued, summary = self.merge_reports(issued, monthly)
                    notes.append(summary)
                except Exception as exc:
                    notes.append(f"monthly cross-check unavailable ({type(exc).__name__}: {exc})")
            permits.extend(issued)
            successful_sources += 1
        except Exception as exc:
            issuance_error = f"Permit report unavailable ({type(exc).__name__}: {exc})."
            notes.append(issuance_error)

        # 2) Orem's published Active Projects Being Built sheet. Orem says this
        # list is updated weekly. Only explicit ground-up/new-construction rows
        # become sales leads; remodel/interior-finish noise is intentionally ignored.
        try:
            response = session.get(self.active_projects_csv, timeout=45)
            response.raise_for_status()
            active = self.parse_active_projects_csv(response.text, self.active_projects_page)
            permits.extend(active)
            snapshot = max((p.issued_date for p in active), default="unknown")
            notes.append(f"active-projects sheet: {len(active)} explicit new-build leads; snapshot {snapshot}")
            successful_sources += 1
        except Exception as exc:
            notes.append(f"active-projects sheet unavailable ({type(exc).__name__}: {exc})")

        # 3) Latest Development Review Committee agenda. These rows are stored as
        # non-qualifying planning observations today, so they improve stage/freshness
        # visibility without pretending a planning review is an issued permit.
        try:
            agenda_url, agenda_date = self.discover_latest_drc_agenda(session)
            response = session.get(agenda_url, timeout=45)
            response.raise_for_status()
            planning = self.parse_drc_agenda_html(response.text, agenda_date, agenda_url)
            permits.extend(planning)
            notes.append(f"latest DRC agenda: {agenda_date}; {len(planning)} planning items")
            successful_sources += 1
        except Exception as exc:
            notes.append(f"DRC agenda unavailable ({type(exc).__name__}: {exc})")

        if successful_sources == 0:
            raise RuntimeError("All Orem public sources failed")

        return CollectionResult(
            self.name,
            permits,
            primary_url,
            "; ".join(notes),
            scope_id=scope_id,
            issuance_error=issuance_error,
        )

    def discover_report_urls(self, session: requests.Session, as_of: date | None = None) -> tuple[str, str | None]:
        response = session.get(self.landing_url, timeout=45)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        year = (as_of or date.today()).year
        cumulative: dict[int, set[str]] = {}
        monthly = []
        for anchor in soup.find_all("a", href=True):
            text = " ".join(anchor.stripped_strings)
            href = urljoin(self.landing_url, anchor["href"])
            if not href.lower().endswith(".pdf"):
                continue
            title = ANNUAL_REPORT.fullmatch(text)
            if title and year - 1 <= int(title[1]) <= year:
                cumulative.setdefault(int(title[1]), set()).add(href)
            if "monthly building permit reports" in text.lower():
                monthly.append(href)
        report_year = max(cumulative, default=year)
        annual_urls = cumulative.get(report_year, set())
        if len(annual_urls) != 1:
            raise RuntimeError("Could not identify one Orem annual building-permit PDF")
        return annual_urls.pop(), next((href for href in monthly if str(report_year) in href), None)

    @staticmethod
    def merge_reports(cumulative: list[Permit], monthly: list[Permit]) -> tuple[list[Permit], str]:
        def identity(permit):
            address = " ".join(re.findall(r"[A-Z0-9]+", permit.address.upper()))
            return permit.issued_date, permit.permit_type.casefold(), address

        by_key = {}
        conflicts = set()
        for permit in cumulative:
            prior = by_key.setdefault(permit.key, permit)
            if identity(prior) != identity(permit):
                conflicts.add(permit.key)
        cumulative_keys = set(by_key)
        confirmed = set()
        for permit in monthly:
            prior = by_key.setdefault(permit.key, permit)
            if identity(prior) != identity(permit):
                conflicts.add(permit.key)
            elif permit.key in cumulative_keys:
                prior.raw["corroborating_source_url"] = permit.source_url
                confirmed.add(permit.key)
        for key in conflicts:
            by_key.pop(key)
        return list(by_key.values()), (
            f"monthly report: {len(confirmed - conflicts)} dates, types and addresses confirmed, "
            f"{len(by_key.keys() - cumulative_keys)} additional rows, "
            f"{len(conflicts)} conflicts held for review"
        )

    @classmethod
    def parse_active_projects_csv(cls, text: str, source_url: str) -> list[Permit]:
        rows = list(csv.reader(io.StringIO(text)))
        if not rows:
            return []
        headers = [cell.strip() for cell in rows[0]]
        if len(headers) < 4:
            raise RuntimeError(f"Unexpected Orem active-projects columns: {headers}")
        snapshot_header = headers[3].strip()
        try:
            snapshot = datetime.strptime(snapshot_header, "%B %d, %Y").date().isoformat()
        except ValueError as exc:
            raise RuntimeError(f"Could not parse Orem active-projects snapshot date: {snapshot_header!r}") from exc

        permits: list[Permit] = []
        for row in rows[1:]:
            row = row + [""] * (4 - len(row))
            project, address, description, status = (cell.strip() for cell in row[:4])
            if not project and not address:
                continue
            desc = description.lower()
            status_lower = status.lower()

            # Fail closed: only explicit ground-up categories become leads. Orem's
            # sheet is dominated by remodel/interior-finish work that we do not want.
            is_ground_up = (
                desc == "new commercial building"
                or desc in {"single family dwelling", "town homes"}
                or "new multifamily" in desc
                or "new multi-family" in desc
                or "new apartment" in desc
                or "new townhome" in desc
                or "new town home" in desc
                or "new duplex" in desc
            )
            if not is_ground_up or status_lower == "completed":
                continue

            digest = hashlib.sha1(
                f"{project}|{address}|{description}".lower().encode("utf-8")
            ).hexdigest()[:12].upper()
            permits.append(
                Permit(
                    state="UT",
                    jurisdiction="Orem",
                    permit_number=f"OREM-APB-{digest}",
                    issued_date=snapshot,
                    permit_type=description,
                    project_name=project,
                    address=address,
                    status=status or None,
                    source_name="City of Orem Active Projects Being Built",
                    source_url=source_url,
                    raw={
                        "project_name": project,
                        "address": address,
                        "description": description,
                        "construction_status": status,
                        "source_snapshot_date": snapshot,
                        "date_semantics": "source_snapshot_date",
                        "lead_stage": (
                            "PLANNING"
                            if "plan review" in status_lower
                            else "READY_TO_ISSUE"
                            if "ready to issue" in status_lower
                            else "CONSTRUCTION"
                        ),
                    },
                )
            )
        return permits

    def discover_latest_drc_agenda(self, session: requests.Session) -> tuple[str, str]:
        response = session.get(self.public_notices_url, timeout=45)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        candidates: list[tuple[date, str]] = []
        for anchor in soup.find_all("a", href=True):
            text = " ".join(anchor.stripped_strings)
            lower = text.lower()
            if "development review committee" not in lower or "agenda" not in lower:
                continue
            match = AGENDA_DATE_RE.search(text)
            if not match:
                continue
            month, day, year = (int(value) for value in match.groups())
            agenda_date = date(year, month, day)
            candidates.append((agenda_date, urljoin(self.public_notices_url, anchor["href"])))
        if not candidates:
            raise RuntimeError("Could not discover latest Orem DRC agenda")
        agenda_date, agenda_url = max(candidates, key=lambda item: item[0])
        return agenda_url, agenda_date.isoformat()

    @classmethod
    def parse_drc_agenda_html(cls, html: str, agenda_date: str, source_url: str) -> list[Permit]:
        soup = BeautifulSoup(html, "html.parser")
        permits: list[Permit] = []
        seen: set[str] = set()
        planning_terms = (
            "site plan",
            "final plat",
            "preliminary plat",
            "rezone",
            "general plan",
            "conditional use",
            "annexation",
        )
        for item in soup.find_all("li"):
            text = " ".join(item.stripped_strings).strip()
            lower = text.lower()
            if not text or not any(term in lower for term in planning_terms):
                continue
            if text in seen:
                continue
            seen.add(text)
            address = ""
            match = re.search(r"located generally at\s+(.+)$", text, flags=re.I)
            if match:
                address = match.group(1).strip()
            project = re.sub(r"\s*[–—-]\s*Located generally at.*$", "", text, flags=re.I).strip()
            digest = hashlib.sha1(text.lower().encode("utf-8")).hexdigest()[:12].upper()
            permits.append(
                Permit(
                    state="UT",
                    jurisdiction="Orem",
                    permit_number=f"OREM-DRC-{digest}",
                    issued_date=agenda_date,
                    permit_type="Planning Review",
                    project_name=project,
                    address=address,
                    status="Under Plan Review",
                    source_name="City of Orem Development Review Committee",
                    source_url=source_url,
                    raw={
                        "agenda_item": text,
                        "agenda_date": agenda_date,
                        "date_semantics": "planning_agenda_date",
                        "lead_stage": "PLANNING",
                    },
                )
            )
        return permits

    @classmethod
    def parse_pdf(cls, content: bytes, source_url: str) -> list[Permit]:
        permits: list[Permit] = []
        report_url = urldefrag(source_url).url
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            for page_number, page in enumerate(pdf.pages, start=1):
                for line in cls._group_lines(page.extract_words()):
                    if not line:
                        continue
                    date_text = cls._segment(line, 0, 95)
                    if not DATE_RE.match(date_text):
                        continue
                    number = cls._segment(line, 95, 145)
                    permit_type = cls._segment(line, 145, 244)
                    builder = cls._segment(line, 244, 382)
                    address = cls._segment(line, 382, None)
                    valuation = VALUATION_RE.search(address)
                    valuation_text = valuation[1] if valuation else ""
                    if valuation:
                        address = address[:valuation.start()].strip()
                    if not number or not permit_type:
                        continue
                    permits.append(
                        Permit(
                            state="UT",
                            jurisdiction="Orem",
                            permit_number=number,
                            issued_date=cls._iso_date(date_text),
                            permit_type=permit_type,
                            contractor=builder if builder.casefold() not in {
                                "", "-", "tbd", "unknown", "owner/builder", "home owner", "homeowner",
                            } else None,
                            address=address,
                            valuation=cls._money(valuation_text),
                            source_name="City of Orem Building Permit Statistics",
                            source_url=f"{report_url}#page={page_number}",
                            raw={
                                "date": date_text,
                                "permit_number": number,
                                "permit_type": permit_type,
                                "builder": builder,
                                "contractor_role": "Builder (city permit report)" if builder else None,
                                "site_address": address,
                                "valuation": valuation_text,
                                "date_semantics": "permit_issued_date",
                                "lead_stage": "PERMITTED",
                            },
                        )
                    )
        return permits

    @staticmethod
    def _group_lines(words: list[dict]) -> list[list[dict]]:
        lines: list[list[dict]] = []
        for word in sorted(words, key=lambda w: (w["top"], w["x0"])):
            for line in lines:
                if abs(line[0]["top"] - word["top"]) <= 1.0:
                    line.append(word)
                    break
            else:
                lines.append([word])
        return [sorted(line, key=lambda w: w["x0"]) for line in lines]

    @staticmethod
    def _segment(line: list[dict], left: float, right: float | None) -> str:
        return " ".join(
            w["text"] for w in line
            if w["x0"] >= left and (right is None or w["x0"] < right)
        ).strip()

    @staticmethod
    def _iso_date(value: str) -> str:
        month, day, year = (int(part) for part in value.split("/"))
        return date(year, month, day).isoformat()

    @staticmethod
    def _money(value: str) -> float | None:
        cleaned = value.replace("$", "").replace(",", "").strip()
        try:
            return float(cleaned) if cleaned else None
        except ValueError:
            return None

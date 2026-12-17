from __future__ import annotations

import re
from dataclasses import replace
from datetime import datetime
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from .base import CollectionResult, new_session
from .public_notices import notice_details
from ..models import Permit


EXCLUDED_SIGNALS = (
    "text amendment",
    "community plan update",
    "street vacation",
    "alley vacation",
    "alley closure",
    "designation of",
    "landmark site",
    "daily water use limits",
    "definition of family",
    "expiration of land use approvals",
)


class SaltLakeCityCollector:
    name = "Salt Lake City"
    SCOPE_ID = "slc-planning-commission-agendas-v1"
    landing_url = "https://www.utah.gov/pmn/sitemap/publicbody/1274.html"
    notices_url = landing_url
    interval_hours = 24
    window = 3

    @staticmethod
    def _verified_page(session, url):
        response = session.get(url, timeout=30, allow_redirects=False)
        response.raise_for_status()
        if response.status_code != 200 or response.url != url:
            raise ValueError("Unexpected Utah Public Notice response")
        return response.text

    @staticmethod
    def _authority(page, entity_label, body_label):
        for label, value in ((entity_label, "Salt Lake City"), (body_label, "Planning Commission")):
            field = page.find("dt", string=label)
            entry = field and field.find_next_sibling("dd")
            if not entry or entry.get_text(" ", strip=True) != value:
                raise ValueError("Unverified planning authority")

    @classmethod
    def _editions(cls, html):
        page = BeautifulSoup(html, "html.parser")
        cls._authority(page, "Entity Name", "Public Body Name")
        index = {}
        for link in page.select('tr a[href^="/pmn/sitemap/notice/"]'):
            title = link.get_text(" ", strip=True)
            if not re.search(r"Planning Commission.*Agenda", title, re.I) or "cancel" in title.lower():
                continue
            if not re.fullmatch(r"/pmn/sitemap/notice/\d+\.html", link["href"]):
                raise ValueError("Unexpected Utah agenda link")
            date_column = link.find_parent("td").find_next_sibling("td")
            day = datetime.strptime(date_column.get_text(strip=True).split()[0], "%Y/%m/%d").date().isoformat()
            url = urljoin(cls.landing_url, link["href"])
            if index.setdefault(day, url) != url:
                raise ValueError("Competing agendas for one meeting")
        if len(index) < cls.window:
            raise ValueError("Incomplete Salt Lake City agenda index")
        return sorted(index.items(), reverse=True)[:cls.window]

    def collect(self, session: requests.Session | None = None) -> CollectionResult:
        session = session or new_session()
        editions = self._editions(self._verified_page(session, self.landing_url))
        permits = []
        for day, url in editions:
            html = self._verified_page(session, url)
            page = BeautifulSoup(html, "html.parser")
            self._authority(page, "Entity", "Public Body")
            body = page.select_one("#publicBodyId")
            event, agenda = notice_details(html)
            if not body or body.get_text(strip=True) != "1274" or event != day:
                raise ValueError("Wrong Salt Lake City agenda date or body")
            permits.extend(self.parse_agenda(agenda, day, url))
        if not permits:
            raise ValueError("No verifiable site petitions in Salt Lake City meeting agendas")
        # A petition can move between meetings or appear in an amended agenda.
        # Coalesce before handing the records to the ordinary history reconciliation.
        permits = self.bind_petitions(permits, {})
        scope = f"Three newest listed City Planning Commission agendas, {editions[-1][0]} through {editions[0][0]}"
        return CollectionResult(
            self.name, permits, self.landing_url,
            f"{scope}. {len(permits)} site-specific petition groups. Meeting dates only. "
            "The open-house page returned HTTP 403 and is no longer polled. Earlier postings retained. "
            "No decisions or building issuances established.",
            scope_id=self.SCOPE_ID,
            coverage_metadata={"report_scope": scope, "coverage_is_partial": True,
                               "coverage_scope_note": "Only site-specific agenda items with City petition numbers.",
                               "coverage_next_step": "Obtain a separate authorized City issued-building register."},
        )

    @classmethod
    def parse_agenda(cls, agenda, day, url):
        if "PLANNING COMMISSION AGENDA" not in agenda.upper() or "MEETING OPENING" not in agenda.upper():
            raise ValueError("Missing or incomplete Salt Lake City agenda")
        if datetime.strptime(day, "%Y-%m-%d").strftime("%B %d, %Y").replace(" 0", " ") not in agenda[:160]:
            raise ValueError("Salt Lake City agenda header disagrees with meeting date")
        parts = re.split(r"(?m)^\s*(\d+)\.\s+", agenda.split("RECORDS:")[0])
        items = parts[2::2]
        if not items or list(map(int, parts[1::2])) != list(range(1, len(items) + 1)):
            raise ValueError("Unrecognized Salt Lake City agenda structure")
        records = []
        for item in items:
            title, sep, content = item.strip().partition(" - ")
            if not sep and "Petition Number" in title:
                raise ValueError("Unrecognized planning petition heading")
            if not sep or any(signal in title.lower() for signal in EXCLUDED_SIGNALS):
                continue
            title = cls._clean(title)
            location = re.search(r"\bat (?:approximately )?(\d[^\n]{2,105})$", title, re.I)
            block = re.search(r"\bbounded by ([^.\n]{6,150})\.", content, re.I)
            if location:
                address = cls._clean(location[1])
            elif block and "development agreement" in title.lower():
                address = "Bounded by " + cls._clean(block[1])
            else:
                continue  # e.g. citywide code changes, minutes, training
            ids = []
            for label in re.findall(r"(?i)Petition Number(?:s|\(s\))?:\s*([^\n]+)", content):
                ids.extend(cls._petition_numbers(label))
            ids = list(dict.fromkeys(ids))
            if not ids:
                raise ValueError("Site-specific agenda item did not identify its petitions")
            # Take only the proposal, never the meeting footer or staff contact block.
            proposal = cls._clean(re.split(r"\(Staff Contact:|\n|Petition Number", content, maxsplit=1, flags=re.I)[0])
            if not proposal or "@" in proposal:
                raise ValueError("Unverified planning description")
            units = re.search(r"\b(?:develop|construct|build) (?:a |an )?(\d{1,4})-unit\b", proposal, re.I)
            party = {}
            if representative := re.match(r"^([^,]{3,75}), representing the property owner,", proposal, re.I):
                party = {"reported_party_name": representative[1], "reported_party_role": "Owner representative"}
            elif engineer := re.match(r"^([^,]{3,75}), an engineer with ([^,]{3,80}),", proposal, re.I):
                party = {"reported_party_name": engineer[1], "reported_party_role": "Engineer with " + engineer[2]}
            elif submitter := re.match(r"^([^,]{3,90}) submitted a zoning amendment\b", proposal, re.I):
                party = {"reported_party_name": submitter[1], "reported_party_role": "Zoning amendment submitter"}
            evidence = {"meeting_date": day, "source_url": url, "petition_numbers": ids,
                        "title": title, "address": address, "proposal": proposal}
            records.append(Permit(
                state="UT", jurisdiction=cls.name, permit_number=f"SLC-PLAN-{ids[0]}",
                issued_date=day, address=address, permit_type=cls._permit_type("", title),
                source_name="Salt Lake City Planning Commission", source_url=url, project_name=title,
                status="Planning Commission agenda item", units=int(units[1]) if units else None,
                raw={**party, "lead_stage": "PLANNING", "date_semantics": "planning_commission_meeting_date",
                     "source_kind": "official_planning_agenda", "agency_case_number": ids[0],
                     "petition_numbers": ids, "description": proposal, "commission_agendas": [evidence]},
            ))
        return records

    @classmethod
    def bind_petitions(cls, observations, existing):
        """Keep the original City project key even when a companion petition is listed first."""
        index = {}
        current = {}
        for row in existing.values():
            if row.jurisdiction == cls.name and row.permit_number.startswith("SLC-PLAN-"):
                for number in row.raw["petition_numbers"]:
                    index.setdefault(number, set()).add(row.key)
        for row in sorted(observations, key=lambda item: item.issued_date):
            numbers = row.raw["petition_numbers"]
            matches = set().union(*(index.get(number, set()) for number in numbers))
            if len(matches) > 1:
                raise ValueError("Planning petitions span multiple retained cases")
            key = next(iter(matches), row.key)
            prior = current.get(key, existing.get(key))
            raw = dict(row.raw)
            if prior is not None:
                if prior.raw.get("lead_stage") != "PLANNING" or prior.issued_date > row.issued_date:
                    raise ValueError("Incompatible or older planning milestone")
                if (previous_number := re.match(r"^\d+\b", prior.address)) and (
                        current_number := re.match(r"^\d+\b", row.address)
                ) and previous_number[0] != current_number[0]:
                    raise ValueError("Different street numbers on one City planning petition")
                if key in current and prior.issued_date == row.issued_date and prior.raw != raw:
                    raise ValueError("Conflicting same-meeting petition rows")
                previous = list(prior.raw.get("commission_agendas", []))
                for item in raw["commission_agendas"]:
                    if item not in previous:
                        previous.append(item)
                raw["commission_agendas"] = previous
                raw["petition_numbers"] = list(dict.fromkeys([*prior.raw["petition_numbers"], *numbers]))
                if prior.raw.get("date_semantics") == "active_planning_open_house_posted_date":
                    raw["open_house_evidence"] = {
                        "source_url": prior.source_url, "posted_date": prior.issued_date,
                        "project_name": prior.project_name, "address": prior.address, "status": prior.status,
                        "permit_type": prior.permit_type, "units": prior.units, "raw": prior.raw,
                    }
                # An item heading can abbreviate or omit part of the earlier street address.
                # Keep the new location in the dated evidence alongside the retained jobsite.
                row = replace(row, permit_number=prior.permit_number, address=prior.address, raw=raw)
            current[row.key] = row
            for number in numbers:
                index.setdefault(number, set()).add(row.key)
        return list(current.values())

    # Legacy parser retained only for offline replay of earlier open-house evidence.
    @classmethod
    def parse_page(cls, html: str, source_url: str) -> list[Permit]:
        soup = BeautifulSoup(html, "html.parser")
        permits: list[Permit] = []
        for anchor in soup.find_all("a", href=True):
            text = cls._clean(" ".join(anchor.stripped_strings))
            if "Posted on:" not in text or "Application Type:" not in text:
                continue
            if "Petition Number" not in text:
                continue

            posted_date = cls._posted_date(text)
            location = cls._field(text, "Project Location:", "Application Type:")
            application_type = cls._field(
                text,
                "Application Type:",
                ("Petition Number(s):", "Petition Number:"),
            )
            petitions = cls._petition_numbers(text)
            title = cls._clean(text.split("Posted on:", 1)[0])
            if not posted_date or not location or not petitions or not title:
                continue

            normalized = f"{title} {location} {application_type}".lower()
            if location.strip().lower() == "citywide":
                continue
            if any(signal in normalized for signal in EXCLUDED_SIGNALS):
                continue

            permit = Permit(
                state="UT",
                jurisdiction=cls.name,
                permit_number=f"SLC-PLAN-{petitions[0]}",
                issued_date=posted_date,
                permit_type=cls._permit_type(application_type, title),
                address=location,
                project_name=title,
                units=cls._units(text),
                status="Active Planning Online Open House",
                source_name="Salt Lake City Planning - Active Online Open Houses",
                source_url=urljoin(source_url, anchor.get("href", "")),
                raw={
                    "lead_stage": "PLANNING",
                    "posted_date": posted_date,
                    "date_semantics": "active_planning_open_house_posted_date",
                    "petition_numbers": petitions,
                    "application_type": application_type,
                    "project_location": location,
                },
            )
            permits.append(permit)
        return permits

    @staticmethod
    def _clean(value: str) -> str:
        return re.sub(r"\s+", " ", value or "").strip(" .")

    @staticmethod
    def _posted_date(text: str) -> str | None:
        match = re.search(
            r"Posted on:\s*([A-Za-z]+\s+\d{1,2})(?:st|nd|rd|th)?,\s*(\d{4})",
            text,
            flags=re.I,
        )
        if not match:
            return None
        raw = f"{match.group(1)}, {match.group(2)}"
        try:
            return datetime.strptime(raw, "%B %d, %Y").date().isoformat()
        except ValueError:
            return None

    @classmethod
    def _field(
        cls,
        text: str,
        start: str,
        end: str | tuple[str, ...],
    ) -> str:
        starts = re.search(re.escape(start), text, flags=re.I)
        if not starts:
            return ""
        remainder = text[starts.end():]
        endings = (end,) if isinstance(end, str) else end
        positions: list[int] = []
        for marker in endings:
            found = re.search(re.escape(marker), remainder, flags=re.I)
            if found:
                positions.append(found.start())
        value = remainder[: min(positions)] if positions else remainder
        return cls._clean(value)

    @staticmethod
    def _petition_numbers(text: str) -> list[str]:
        values = re.findall(r"\bPLN[A-Z]{2,8}\d{4}-\d{4,5}\b", text, flags=re.I)
        result: list[str] = []
        for value in values:
            normalized = value.upper()
            if normalized not in result:
                result.append(normalized)
        return result

    @staticmethod
    def _permit_type(application_type: str, title: str) -> str:
        lowered = f"{application_type} {title}".lower()
        if "new construction" in lowered:
            return "Planning New Construction Review"
        if "preliminary subdivision" in lowered or "subdivision" in lowered:
            return "Planning Subdivision/Plat"
        if "planned development" in lowered:
            return "Planning Planned Development"
        if "design review" in lowered:
            return "Planning Design Review"
        if "conditional use" in lowered:
            return "Planning Conditional Use"
        if "zoning map" in lowered or "rezone" in lowered:
            return "Planning Rezone"
        if "general plan" in lowered:
            return "Planning General Plan Amendment"
        if "major alteration" in lowered:
            return "Planning Major Alteration"
        return "Planning Review"

    @staticmethod
    def _units(text: str) -> int | None:
        for pattern in (
            r"\b(\d{1,4})[- ]unit\b",
            r"\b(\d{1,4})\s+(?:residential\s+)?units\b",
            r"\b(\d{1,4})[- ]lot\b",
        ):
            match = re.search(pattern, text, flags=re.I)
            if match:
                return int(match.group(1))
        return None

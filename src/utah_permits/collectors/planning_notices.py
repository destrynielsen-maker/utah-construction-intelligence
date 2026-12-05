"""Collect site-specific projects from official Utah Public Notice agendas."""

from __future__ import annotations

import hashlib
import re
from datetime import date, timedelta

from .base import CollectionResult, new_session
from .public_notices import notice_details, notice_links
from ..models import Permit


PUBLIC_BODY_URL = "https://www.utah.gov/pmn/sitemap/publicbody/{}.html"
_NOTICE_TITLE = r"^(?!.*(?:cancell?ation|minutes|audio|recording|regular meeting schedule|annual meeting schedule)).+"
_ITEM = re.compile(
    r"\n\s*\n|\n(?=[ \t]*(?:\d{1,2}\.(?=[A-Z])|(?:\d{1,2}(?:\.\d{1,2})?\.|[A-H]|[IVX]{1,5}\.|[A-Z]{1,6}[ -]\d{1,4}-\d{1,6})[.) \t]))",
    re.I,
)
_CASE = re.compile(
    r"\b(?:\d{4}-(?:PP|FP|PDA|DA|CUP|ZC|GPA|SUB|SP|ZA)-\d{1,5}"
    r"|(?:PC|PUD|CUP|SUB|SP|SPR|CPA|ZMA|SMI|DA|Z|C|CA|DR|ZC|PLAT|PLANSUB|PLANCUP)"
    r"[ -]\d{1,6}-\d{2,6}|PL-\d{2}-\d{3,8}|PL(?:PPA|CUP|RZ|SUB)\d{7,12}|(?:CUP|SUB|RZN)20\d{2}-\d{3,9})(?![\w-])", re.I,
)
_ACTIONS = (
    (r"\b(?:preliminary plat|preliminary subdivision|subdivision preliminary)\b", "Preliminary plat"),
    (r"\b(?:final plat|final subdivision|subdivision final)\b", "Final plat"),
    (r"\b(?:site plan|project plan|design review|development plan)\b", "Site or design review"),
    (r"\b(?:development agreement|planned development(?: amendment)?)\b", "Development agreement"),
    (r"\b(?:zone change|zoning map amendment|rezon(?:e|ing)|zoning amendment)\b", "Rezoning"),
    (r"\b(?:subdivision|plat amendment|lot split|lot line adjustment|lot consolidation)\b", "Subdivision or plat review"),
    (r"\bconditional use(?: permit)?\b", "Conditional use review"),
    (r"\bannexation\b", "Annexation"),
)
_LOCATOR = re.compile(
    r"\b(?:located|situated)\s+(?:(?:generally|approximately|roughly)\s+)?(?:at|near|in the vicinity of)\s+"
    r"|\b(?:located|situated)\s+(?=approx(?:imately)?\.?\s+\d)"
    r"|\b(?:site location|project location|property address|location|address)\s*:\s*"
    r"|\b(?:project|property|development|building|facility|site|warehouse|apartments|subdivision)\s+at\s+",
    re.I,
)
_ADDRESS = re.compile(
    r"\b\d{1,6}(?:-\d{1,6})?\s+"
    r"(?:(?:north|south|east|west|[NSEW])\.?\s+\d{1,6}\s*(?:north|south|east|west|[NSEW])\b"
    r"|(?:(?:north|south|east|west|[NSEW])\.?\s+)?(?:highway|hwy|state route|sr[ -]?|us[ -]?)\s*\d{1,4}\b"
    r"|(?:[NSEW]\.\s+)?(?:(?!(?:at|on|in|the|a|an|and|between|approximately|zoning|district|private)\b)"
    r"[A-Z][A-Za-z'’-]*\s+){1,6}(?:street|st|avenue|ave|road|rd|way|drive|dr|lane|ln|"
    r"boulevard|blvd|court|ct|circle|cir|trail|trl|parkway|pkwy|place|terrace|loop)\b"
    r"|(?:north|south|east|west|[NSEW])\.?\s+main\b)",
    re.I,
)
_PARCEL = re.compile(
    r"\b(?:parcel(?:\s+(?:number|no\.?|id|#))?|tax\s+id|APN|TIN)\s*[:#]?\s*"
    r"([A-Z0-9]{1,7}(?:-[A-Z0-9]{1,8}){1,5}|\d{6,16})\b", re.I,
)
_INFRASTRUCTURE_ONLY = re.compile(r"\b(?:sewer main|water tank|pump station|pump house|storm drain|sign permit|cell tower|utility easement)\b", re.I)
_ITEM_ADDRESS = re.compile(r"(?:(?<=,)|(?<= –)|(?<= -)|(?<= at)|^)[ \t]*(?=\d)", re.I)
_APPROXIMATE = re.compile(r"(?:approx(?:imately)?\.?|generally|about)\s+", re.I)
_APPROXIMATE_SITE = re.compile(
    r"\b(?:located|site is)\s+(?:(?:at|on|near)\s+)?"
    r"((?:(?:north|south|east|west) of |(?:the )?(?:north|south|east|west)(?:east|west)? corner of )"
    r"[^.;,]{3,100})", re.I,
)
_STREET_REFERENCE = re.compile(r"\b(?:street|st|avenue|road|rd|drive|dr|parkway|pkwy|boulevard|blvd)\b|\b\d+\s*[NSEW]\b", re.I)


class PlanningNoticeCollector:
    SCOPE_ID = "state-site-specific-planning-v1"
    interval_hours = 24
    notice_limit = 4

    def __init__(self, name: str, body: int):
        self.name = name
        self.landing_url = PUBLIC_BODY_URL.format(body)

    def collect(self, session=None, *, today: date | None = None) -> CollectionResult:
        session = session or new_session()
        today = today or date.today()
        index = session.get(self.landing_url, timeout=15)
        index.raise_for_status()
        urls = notice_links(index.text, index.url, _NOTICE_TITLE)[: self.notice_limit]
        seen = {}
        for url in urls:
            notice = session.get(url, timeout=12)
            notice.raise_for_status()
            for permit in self.parse_notice(notice.text, notice.url):
                if not (today - timedelta(days=150)).isoformat() <= permit.issued_date <= (today + timedelta(days=45)).isoformat():
                    continue
                previous = seen.get(permit.key)
                if previous is None or permit.issued_date > previous.issued_date:
                    seen[permit.key] = permit
        return CollectionResult(
            self.name, list(seen.values()), self.landing_url,
            "Official planning agendas. Dates are hearings or meetings and may be scheduled.",
            scope_id=self.SCOPE_ID,
        )

    def parse_notice(self, html: str, url: str) -> list[Permit]:
        meeting_date, agenda = notice_details(html)
        if not meeting_date or re.search(r"\b(?:meeting (?:is |has been )?cancell?ed|notice of cancellation)\b", agenda[:500], re.I):
            return []
        permits = {}
        for item in _ITEM.split(agenda):
            item = " ".join(item.split())
            if len(item) < 32 or re.match(
                r"^(?:notice is hereby|public notice is hereby|meeting will be held|the .{0,75} will hold|"
                r"in accordance|minutes of|posted on|please note|pursuant to)", item, re.I
            ):
                continue
            if re.search(r"\b(?:text amendment|demolition only|zone text|land use ordinance text|shelter for victims of domestic abuse)\b", item, re.I) or re.search(r"\b(?:cancelled|canceled|withdrawn|short[- ]term rental|copy of the application)\b", item[:150], re.I):
                continue
            action = next(((m, label) for pattern, label in _ACTIONS if (m := re.search(pattern, item, re.I))), None)
            if not action or _INFRASTRUCTURE_ONLY.search(item):
                continue
            match, label = action
            subject = item.split("(Staff", 1)[0]
            case = _CASE.search(subject)
            heading = re.match(r"^(?:[A-Z0-9]{1,3}[.)]\s*)", subject, re.I)
            location_match = _LOCATOR.search(subject, match.start())
            address_match = _ADDRESS.match(subject, heading.end() if heading else 0)
            if not address_match and location_match:
                start = location_match.end()
                prefix = _APPROXIMATE.match(subject, start)
                address_match = _ADDRESS.match(subject, prefix.end() if prefix else start)
            if not address_match and not location_match:
                address_match = next((m for marker in _ITEM_ADDRESS.finditer(subject, match.end())
                                      if (m := _ADDRESS.match(subject, marker.end()))), None)
            parcel = _PARCEL.search(subject)
            approximate = _APPROXIMATE_SITE.search(subject, match.end()) if not address_match else None
            site = approximate[1].strip() if approximate and _STREET_REFERENCE.search(approximate[1]) else None
            if address_match and re.search(r"(?:council chambers|county offices|city offices|weber center|city hall)\b",
                                          subject[max(0, address_match.start() - 55):address_match.start()], re.I):
                address_match = None
            if not address_match and not parcel and not site:
                continue
            address = address_match[0].rstrip(" .") if address_match else ""
            apn = parcel[1] if parcel else None
            detail = re.split(r"\s+(?:Applicant|Planner|Staff|Presenter)(?:\s*[:-]|\s*\()", subject, maxsplit=1, flags=re.I)[0]
            detail = re.sub(r"^[\s\d.)*]+", "", detail).strip()
            detail = re.sub(r"\b[\w.+-]+@[\w.-]+\.[A-Z]{2,}\b|\b\d{3}[-.]\d{3}[-.]\d{4}\b", "", detail, flags=re.I)
            if case:
                identity = case[0].upper().replace(" ", "-")
            else:
                site_key = re.sub(r"[^a-z0-9]", "", (address or apn or site).lower())
                identity = hashlib.sha256(f"{label}|{site_key}".encode()).hexdigest()[:12].upper()
            permit = Permit(
                "UT", self.name, f"PLAN-{identity}", meeting_date, label, address,
                f"Utah Public Notice · {self.name}", url,
                project_name=f"{label} · {address or apn or site}", apn=apn,
                status="Planning hearing or agenda item",
                raw={"lead_stage": "PLANNING", "date_semantics": "planning_commission_meeting_date",
                     "source_kind": "official_planning_agenda", "approximate_location": site,
                     "agenda_item": detail[:450], "agency_case_number": case[0] if case else None},
            )
            permits[permit.key] = permit
        return list(permits.values())

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

from .agency_exports import DISTRICT
from .collectors.planning_notices import PlanningNoticeCollector
from .models import Permit


_INVENTORY = json.loads(Path(__file__).with_name("utah_jurisdictions.json").read_text(encoding="utf-8"))
_MSD_SERVICE_AREAS = {"Brighton", "Copperton", "Emigration Canyon", "Kearns", "Magna", "White City"}
_MSD_BUILDING = "https://www.msd.utah.gov/205/Building-Services"
_EXPORT_GAPS = {
    DISTRICT: (
        "The public BuildingPermits layer ends June 2, 2022. Request a current register for the MSD's service areas.",
        _MSD_BUILDING,
    ),
    "Salt Lake City": (
        "Accela supports individual record research. Bulk date-range coverage could not be verified. The GIS archive ends February 21, 2025.",
        "https://www.slc.gov/buildingservices/how-to-research-building-permits-online/",
    ),
    "Summit County": (
        "The county publishes individual permits in a PDF. Request a regular export for missing periods and fields.",
        "https://www.summitcountyutah.gov/558/Issued-Building-Permits",
    ),
}


def known_authorities() -> set[str]:
    return set(_INVENTORY["county"]) | set(_INVENTORY["municipality"]) | _MSD_SERVICE_AREAS | {DISTRICT}


def planning_collectors() -> list[PlanningNoticeCollector]:
    return [PlanningNoticeCollector(name, body, _INVENTORY.get("planning_attachments", {}).get(name))
            for name, body in _INVENTORY["planning_bodies"].items()]


def write_coverage(data_dir: Path, source_status: list[dict], permits: list[Permit], projects: list[Permit],
                   current_keys: set[str], generated_at: str) -> None:
    health = defaultdict(list)
    for entry in source_status:
        health[entry.get("issuing_authority", entry["source"])].append(entry)
    issued = Counter()
    issued_by_type = defaultdict(Counter)
    current_by_type = defaultdict(Counter)
    agency_permit_types = defaultdict(Counter)
    latest = {}
    for permit in permits:
        if permit.has_issue_date:
            latest[permit.jurisdiction] = max(latest.get(permit.jurisdiction, ""), permit.issued_date)
            if permit.permit_type:
                agency_permit_types[permit.jurisdiction][permit.permit_type] += 1
            if permit.qualifies:
                issued[permit.jurisdiction] += 1
                issued_by_type[permit.jurisdiction][permit.classification] += 1
        if permit.key in current_keys:
            current_by_type[permit.jurisdiction][permit.classification] += 1
    current = Counter(p.jurisdiction for p in permits if p.key in current_keys)
    activity = Counter(p.jurisdiction for p in projects)
    rows = []
    authorities = {
        "county": set(_INVENTORY["county"]) | {p for p in health if p.endswith(" County")},
        "municipality": set(_INVENTORY["municipality"]) | _MSD_SERVICE_AREAS |
                        {p for p in health if p != DISTRICT and not p.endswith(" County")},
        "district": {DISTRICT},
    }
    for authority_type, names in authorities.items():
        for name in sorted(names):
            statuses = health[name]
            success = next((s for s in statuses if s.get("issued_records_seen") and s.get("freshness_status") == "fresh"
                            and s["status"] in {"healthy", "warning"}), None)
            status = success or next((s for s in statuses if s.get("newest_permit_date")), None) or next(iter(statuses), {})
            gap, agency_url = _EXPORT_GAPS.get(name, (_INVENTORY["notes"].get(name), None))
            if name in _MSD_SERVICE_AREAS and not success:
                gap = f"The MSD provides building permit services here. See {DISTRICT} for the issued-permit coverage gap."
                agency_url = _MSD_BUILDING
            if success:
                coverage_status = "live"
            elif name in _EXPORT_GAPS or name in _MSD_SERVICE_AREAS or any(s.get("source_kind") == "agency_permit_export" for s in statuses):
                coverage_status = "export_needed"
            elif statuses or issued[name]:
                coverage_status = "partial"
            else:
                coverage_status = "source_unavailable"
                gap = gap or "A usable individual issued-permit source has yet to be verified."
            counties = [name] if authority_type == "county" else (
                ["Salt Lake County"] if name == DISTRICT or name in _MSD_SERVICE_AREAS else _INVENTORY["municipal_counties"].get(name, [])
            )
            rows.append({
                "name": name, "type": authority_type, "source_status": status.get("status"),
                "coverage_status": coverage_status, "counties": counties,
                "source_url": agency_url or status.get("source_url") or _INVENTORY["candidate_sources"].get(name),
                "issued_records": issued[name], "current_issued": current[name], "planning_records": activity[name],
                "issued_by_type": dict(issued_by_type[name]), "current_by_type": dict(current_by_type[name]),
                "observed_permit_types": dict(agency_permit_types[name]),
                "latest_issuance": max(filter(None, [latest.get(name), *(s.get("newest_permit_date") for s in statuses)]), default=None),
                "last_issuance_success_at": max(filter(None, (s.get("last_issuance_success_at") for s in statuses)), default=None),
                "gap": gap,
            })
    (data_dir / "coverage.json").write_text(
        json.dumps({"generated_at": generated_at, "jurisdictions": rows}, indent=2), encoding="utf-8",
    )

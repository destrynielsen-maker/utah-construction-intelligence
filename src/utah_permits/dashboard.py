from __future__ import annotations

import json
import math
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from .models import Permit
from .coverage import normalize_source_health, write_coverage


def _dashboard_row(permit: Permit, current_issued_keys: set[str],
                   retained_issued_keys: set[str] | None = None) -> dict:
    stage = ("project" if not permit.has_issue_date else "completed" if permit.is_completed
             else "inactive" if permit.is_inactive else "issued")
    raw = permit.raw
    date_type = raw.get("date_semantics")
    kind = ("building_permit" if permit.has_issue_date else
            "building_application" if date_type == "application_recorded_date" else
            "planning" if raw.get("lead_stage") == "PLANNING" else "project_activity")
    area_field = "square_footage" if raw.get("square_footage") is not None else "square_feet"
    square_footage = raw.get(area_field)
    if type(square_footage) not in (int, float) or not math.isfinite(square_footage) or square_footage < 0:
        square_footage = None
    area_source = raw.get("square_footage_source_url") or raw.get("field_evidence", {}).get(area_field, {}).get("source_url")
    area_scope = raw.get("square_footage_scope")
    if square_footage is not None:
        if (area_field == "square_feet" and permit.jurisdiction == "South Salt Lake"
                and raw.get("work_classification") == "New medical clinic"):
            area_source = raw.get("corroborating_url") or area_source
            area_scope = area_scope or "Clinic area reported by VA"
        else:
            if permit.jurisdiction == "Ogden" and area_field == "square_feet":
                area_scope = area_scope or "Total square feet on permit form"
            area_source = area_source or permit.source_url
    return {**permit.to_dict(), "record_stage": stage, "record_kind": kind,
            "agency_permit_url": permit.agency_permit_url,
            "current_collection": permit.key in current_issued_keys,
            "retained_issuance": retained_issued_keys is not None and permit.key in retained_issued_keys,
            "issue_date": permit.issued_date if permit.has_issue_date else None,
            "activity_date": (permit.issued_date or None) if stage == "project" else None,
            "activity_date_type": date_type if stage == "project" else None,
            "work_description": raw.get("description"),
            "application_date": raw.get("application_recorded_date"),
            "inspection_date": raw.get("inspection_date"),
            "completion_date": raw.get("completion_date"),
            "contractor_role": raw.get("contractor_role"),
            "square_footage": square_footage,
            "square_footage_scope": area_scope if square_footage is not None else None,
            "square_footage_source_url": area_source if square_footage is not None else None,
            "source_observed_at": raw.get("source_observed_on") or permit.last_seen_at}


def write_public_data(public_dir: Path, permits: list[Permit], source_status: list[dict], generated_at: str,
                      current_issued_keys: set[str], *, retained_issued_keys: set[str] | None = None) -> None:
    qualified = [p for p in permits if p.qualifies]
    source_status = [normalize_source_health(entry, generated_at) for entry in source_status]
    data_dir = public_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "permits.json").write_text(
        json.dumps({"generated_at": generated_at, "permits": [
            _dashboard_row(p, current_issued_keys, retained_issued_keys)
            for p in qualified
        ]}, indent=2),
        encoding="utf-8",
    )
    (data_dir / "sources.json").write_text(
        json.dumps({"generated_at": generated_at, "sources": source_status}, indent=2),
        encoding="utf-8",
    )
    (data_dir / "builders.json").write_text(
        json.dumps({"generated_at": generated_at,
                    "builders": builder_rollups([p for p in qualified if p.key in current_issued_keys],
                                                retained_issued_keys=retained_issued_keys)}, indent=2),
        encoding="utf-8",
    )
    as_of = date.fromisoformat(generated_at[:10])
    cutoff = (as_of - timedelta(days=150)).isoformat()
    upper = (as_of + timedelta(days=45)).isoformat()
    projects = [
        p for p in permits if not p.has_issue_date and not p.is_inactive and not p.is_completed
        and cutoff <= p.issued_date <= upper and (p.address.strip() or p.apn or p.raw.get("approximate_location"))
        and p.raw.get("date_semantics") != "source_snapshot_date"
    ]
    projects.sort(key=lambda p: (p.issued_date, p.jurisdiction, p.permit_number), reverse=True)
    visible_project_keys = {p.key for p in projects}
    archived_applications = [
        p for p in permits if p.raw.get("date_semantics") == "application_recorded_date"
        and p.key not in visible_project_keys and not p.qualifies
    ]
    (data_dir / "planning.json").write_text(
        json.dumps({"generated_at": generated_at, "projects": [_dashboard_row(p, set()) for p in projects],
                    "archived_applications": [_dashboard_row(p, set()) for p in archived_applications]}, indent=2),
        encoding="utf-8",
    )
    write_coverage(data_dir, source_status, permits, projects, current_issued_keys, generated_at,
                   retained_keys=retained_issued_keys)


def builder_rollups(permits: list[Permit], *, retained_issued_keys: set[str] | None = None) -> list[dict]:
    cutoff = (date.today() - timedelta(days=90)).isoformat()
    groups: dict[str, list[Permit]] = defaultdict(list)
    for permit in permits:
        if permit.contractor and permit.issued_date >= cutoff:
            groups[permit.contractor.strip()].append(permit)
    rows = []
    for contractor, items in groups.items():
        rows.append({
            "contractor": contractor,
            "permits_90d": len(items),
            "retained_permits_90d": sum(p.key in retained_issued_keys for p in items) if retained_issued_keys else 0,
            "single_family": sum(p.classification == "SINGLE_FAMILY" for p in items),
            "multifamily": sum(p.classification == "MULTIFAMILY" for p in items),
            "commercial": sum(p.classification == "COMMERCIAL" for p in items),
            "combined_valuation": sum(p.valuation or 0 for p in items),
            "jurisdictions": sorted({p.jurisdiction for p in items}),
            "top_score": max((p.score for p in items), default=0),
        })
    return sorted(rows, key=lambda r: (r["permits_90d"], r["combined_valuation"]), reverse=True)

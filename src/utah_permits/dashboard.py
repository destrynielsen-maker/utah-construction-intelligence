from __future__ import annotations

import json
import math
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .models import Permit
from .coverage import canonical_issuer_id, normalize_source_health, write_coverage
from .permit_events import permit_lifecycle
from .public_contract import (
    CONTRACT_VERSION, COVERAGE_FIELDS, RECORD_FIELDS, SOURCE_FIELDS, mountain_date, write_csv, write_record_csv,
)


def _dashboard_row(permit: Permit, current_issued_keys: set[str],
                   retained_issued_keys: set[str] | None = None) -> dict:
    stage = ("project" if not permit.has_verified_issuance else "completed" if permit.is_completed
             else "inactive" if permit.is_inactive else "issued")
    raw = permit.raw
    date_type = raw.get("date_semantics")
    lifecycle = permit_lifecycle(permit)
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
    return {**permit.to_dict(), **lifecycle, "record_stage": stage,
            "canonical_issuer_id": canonical_issuer_id(permit.jurisdiction),
            "agency_permit_url": permit.agency_permit_url,
            "government_record_url": raw.get("record_url"),
            "current_collection": permit.key in current_issued_keys,
            "retained_issuance": retained_issued_keys is not None and permit.key in retained_issued_keys,
            "activity_date": (permit.issued_date or None) if stage == "project" else None,
            "activity_date_type": date_type if stage == "project" else None,
            "work_description": raw.get("description"),
            "inspection_status": raw.get("inspection_status") or lifecycle["inspection_result"] or (
                permit.status if lifecycle["normalized_stage"] in {"inspection", "inspection_scheduled"} else "unknown"
            ),
            "review_result": raw.get("review_result"),
            "contractor_role": raw.get("contractor_role"),
            "reported_party_name": raw.get("reported_party_name"),
            "reported_party_role": raw.get("reported_party_role"),
            "linked_addresses": raw.get("unit_rows") or raw.get("linked_unit_addresses"),
            "district_service_area": raw.get("district_service_area"),
            "permitting_service_area": raw.get("permitting_service_area") or raw.get("district_service_area"),
            "issued_month": permit.issued_month,
            "square_footage": square_footage,
            "square_footage_scope": area_scope if square_footage is not None else None,
            "square_footage_source_url": area_source if square_footage is not None else None,
            "source_observed_at": raw.get("source_observed_on") or permit.last_seen_at,
            "source_file_sha256": raw.get("source_file_sha256"),
            "source_edition": raw.get("source_edition") or raw.get("agency_report_month"),
            "field_evidence": raw.get("field_evidence"),
            "classifier_version": "utah-new-build-v2",
            "qualification_reason": raw.get("classification_review") or (
                "Reported work meets new-building rules" if permit.qualifies else "New-building scope unverified"
            )}


def write_public_data(public_dir: Path, permits: list[Permit], source_status: list[dict], generated_at: str,
                      current_issued_keys: set[str], *, retained_issued_keys: set[str] | None = None) -> set[str]:
    as_of = mountain_date(generated_at)
    metadata = {"contract_version": CONTRACT_VERSION, "generated_at": generated_at, "as_of_date": as_of.isoformat()}
    applications = [
        p for p in permits if not p.has_issue_date and p.raw.get("date_semantics") == "application_recorded_date"
    ]
    application_keys = {p.key for p in applications}
    qualified = [p for p in permits if p.qualifies and p.key not in application_keys]
    source_status = [normalize_source_health(entry, generated_at) for entry in source_status]
    data_dir = public_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    permit_rows = [_dashboard_row(p, current_issued_keys, retained_issued_keys) for p in qualified]
    (data_dir / "permits.json").write_text(
        json.dumps({**metadata, "csv_fields": RECORD_FIELDS, "permits": permit_rows}, indent=2),
        encoding="utf-8",
    )
    write_record_csv(data_dir / "permits.csv", permit_rows)
    (data_dir / "sources.json").write_text(
        json.dumps({**metadata, "sources": source_status}, indent=2),
        encoding="utf-8",
    )
    write_csv(data_dir / "sources.csv", source_status, SOURCE_FIELDS)
    current = [p for p in qualified if p.key in current_issued_keys]
    named = sum(bool((p.contractor or "").strip()) for p in current)
    (data_dir / "builders.json").write_text(
        json.dumps({**metadata,
                    "population": "Observed current issued records within collected issuer scopes",
                    "observed_current_issued": len(current),
                    "issued_with_named_contractor": named,
                    "issued_without_named_contractor": len(current) - named,
                    "retained_issuance": len(current_issued_keys & (retained_issued_keys or set())),
                    "builders": builder_rollups(current, as_of=as_of, retained_issued_keys=retained_issued_keys)}, indent=2),
        encoding="utf-8",
    )
    cutoff = (as_of - timedelta(days=150)).isoformat()
    upper = (as_of + timedelta(days=45)).isoformat()
    projects = [
        p for p in permits if not p.has_verified_issuance and not p.is_inactive and not p.is_completed
        and p.key not in application_keys
        and cutoff <= p.issued_date <= upper and (p.address.strip() or p.apn or p.raw.get("approximate_location"))
        and p.raw.get("date_semantics") != "source_snapshot_date"
    ]
    projects.sort(key=lambda p: (p.issued_date, p.jurisdiction, p.permit_number), reverse=True)
    applications.sort(key=lambda p: (p.issued_date, p.jurisdiction, p.permit_number), reverse=True)
    project_rows = [_dashboard_row(p, set()) for p in projects]
    application_rows = [_dashboard_row(p, set()) for p in applications]
    (data_dir / "planning.json").write_text(
        json.dumps({**metadata, "csv_fields": RECORD_FIELDS, "projects": project_rows,
                    "archived_applications": application_rows}, indent=2),
        encoding="utf-8",
    )
    (data_dir / "applications.json").write_text(
        json.dumps({**metadata, "csv_fields": RECORD_FIELDS, "applications": application_rows}, indent=2),
        encoding="utf-8",
    )
    write_record_csv(data_dir / "planning.csv", project_rows)
    write_record_csv(data_dir / "applications.csv", application_rows)
    coverage = write_coverage(data_dir, source_status, permits, projects, current_issued_keys, generated_at,
                              retained_keys=retained_issued_keys, applications=applications)
    write_csv(data_dir / "coverage.csv", coverage, COVERAGE_FIELDS)
    return {row["key"] for row in [*permit_rows, *project_rows, *application_rows]}


def builder_rollups(permits: list[Permit], *, as_of: date | None = None,
                    retained_issued_keys: set[str] | None = None) -> list[dict]:
    as_of = as_of or mountain_date(datetime.now(timezone.utc))
    cutoff = (as_of - timedelta(days=90)).isoformat()
    groups: dict[str, list[Permit]] = defaultdict(list)
    for permit in permits:
        if (permit.contractor or "").strip() and cutoff <= permit.issued_date <= as_of.isoformat():
            groups[permit.contractor.strip()].append(permit)
    rows = []
    for contractor, items in groups.items():
        rows.append({
            "contractor": contractor,
            "reported_roles": sorted({p.raw["contractor_role"] for p in items if p.raw.get("contractor_role")}),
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

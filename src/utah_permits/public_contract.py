"""Shared publication windows and stable field order for Utah exports."""
from __future__ import annotations

import csv
import json
import re
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

CONTRACT_VERSION = 1
_DENVER = ZoneInfo("America/Denver")
_FORMULA = re.compile(r"^\s*[=+\-@]|^[\t\r\n]")

COVERAGE_METADATA_FIELDS = (
    "report_scope", "coverage_scope_note", "coverage_is_partial", "coverage_next_step",
    "requested_coverage_start", "requested_coverage_end",
    "verified_coverage_start", "verified_coverage_end", "raw_source_rows", "duplicate_or_child_rows",
    "source_review_count", "report_periods",
)

RECORD_FIELDS = (
    "permit_number", "record_stage", "current_collection", "issued_date", "jurisdiction",
    "address", "permit_type", "classification", "contractor", "units", "valuation", "score",
    "source_url", "construction_type", "construction_type_source_url", "agency_permit_url",
    "key", "work_description", "status", "application_date", "inspection_date", "completion_date",
    "square_footage", "source_observed_at", "project_name", "contractor_role", "record_kind",
    "activity_date", "activity_date_type", "square_footage_scope", "square_footage_source_url",
    "state", "canonical_issuer_id", "apn", "issue_date", "official_status", "normalized_stage",
    "review_date", "review_result", "inspection_status", "inspection_result", "closure_date", "retained_issuance",
    "qualification_reason", "classifier_version", "first_seen_at", "last_seen_at", "government_record_url",
    "source_file_sha256", "source_edition", "field_evidence", "owner", "developer", "architect",
    "reported_party_name", "reported_party_role", "linked_addresses", "district_service_area", "permitting_service_area", "issued_month",
)
SOURCE_FIELDS = (
    "source", "issuing_authority", "source_url", "record_kinds", "technical_status",
    "issuance_status", "freshness_status", "volume_status", "issued_observation_status",
    "attempted_in_publication", "last_attempt_at", "last_success_at", "last_issuance_success_at",
    "last_good_accepted_at", "last_good_records_seen", "scope_id", "report_scope",
    "requested_coverage_start", "requested_coverage_end", "verified_coverage_start",
    "verified_coverage_end", "oldest_permit_date", "newest_permit_date", "records_seen",
    "records_accepted", "issued_records_seen", "project_records_seen", "qualifying_records",
    "current_issued_leads", "retained_issued_leads", "review_count", "polling_interval_hours",
    "raw_source_rows", "duplicate_or_child_rows", "source_review_count", "report_periods",
    "coverage_scope_note", "coverage_is_partial", "coverage_next_step", "excluded_types", "note",
    "latest_issued_month", "issued_month_records_seen",
)
COVERAGE_FIELDS = (
    "name", "canonical_issuer_id", "type", "counties", "service_provider", "technical_status",
    "issuance_technical_status", "issuance_coverage", "acquisition_status", "planning_status",
    "current_count_status", "issued_records", "current_issued", "retained_current_issued", "planning_records", "application_records",
    "issued_by_type", "latest_issuance", "observed_issuance_start", "observed_issuance_end",
    "retained_issuance_start", "retained_issuance_end",
    "verified_coverage_start", "verified_coverage_end", "last_issuance_success_at",
    "last_success_at", "report_scope", "issuance_source_url", "planning_source_url", "gap", "next_step", "service_area",
    "latest_issued_month", "issued_month_records",
)


def mountain_date(when: datetime | str) -> date:
    timestamp = datetime.fromisoformat(when) if isinstance(when, str) else when
    return timestamp.astimezone(_DENVER).date()


def _csv_value(value):
    if isinstance(value, (dict, list, tuple)):
        value = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str) and _FORMULA.search(value):
        return "'" + value
    return value


def write_csv(path: Path, rows: list[dict], fields: tuple[str, ...]) -> None:
    with path.open("w", encoding="utf-8", newline="") as file:
        csv_writer = csv.writer(file, quoting=csv.QUOTE_ALL)
        csv_writer.writerow(fields)
        csv_writer.writerows([_csv_value(row.get(field)) for field in fields] for row in rows)


def write_record_csv(path: Path, rows: list[dict]) -> None:
    write_csv(path, [{**row, "issued_date": row["issue_date"]} for row in rows], RECORD_FIELDS)

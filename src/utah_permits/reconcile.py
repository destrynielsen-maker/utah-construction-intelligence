"""Reconcile compatible official observations without erasing verified facts."""
from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import replace
from datetime import datetime, timezone

from .models import Permit


_FIELDS = (
    "permit_type", "address", "project_name", "building_use", "units", "valuation",
    "contractor", "owner", "developer", "architect", "apn", "area",
    "construction_type",
)
_ORIGIN_FIELDS = {"date_semantics", "lead_stage", "source_kind", "source_observed_on", "source_file_sha256"}
_RAW_EVIDENCE_FIELDS = {
    "record_url", "description", "contractor_role", "completion_date", "inspection_date",
    "application_recorded_date", "square_feet", "square_footage", "work_classification",
    "area_scope", "area_source_url", "square_footage_source_url",
}


def _address_key(address: str) -> str:
    return " ".join(re.findall(r"[A-Z0-9]+", address.upper()))


def alternate_permit_ids(permits: Iterable[Permit]) -> set[str]:
    """Identify plausible alternate spellings without changing an official ID."""
    variants: dict[str, set[str]] = {}
    for permit in permits:
        key = permit.key
        authority, number = key.rsplit(":", 1)
        normalized = authority + ":" + re.sub(r"[^A-Z0-9]", "", number)
        variants.setdefault(normalized, set()).add(key)
    return {key for group in variants.values() if len(group) > 1 for key in group}


def _present(value) -> bool:
    return value is not None and (not isinstance(value, str) or bool(value.strip()))


def _timestamp(value: str | None) -> datetime:
    if not value:
        return datetime.min.replace(tzinfo=timezone.utc)
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return datetime.min.replace(tzinfo=timezone.utc)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _evidence(permit: Permit, field: str, observed_at: str | None) -> dict:
    known = permit.raw.get("field_evidence", {}).get(field)
    if known:
        return known
    evidence = {"source_url": permit.source_url, "observed_at": observed_at}
    if file_hash := permit.raw.get("source_file_sha256"):
        evidence["file_sha256"] = file_hash
    return evidence


def _conflict(incoming: Permit, existing: Permit) -> str | None:
    if incoming.key != existing.key:
        return "official permit identity differs"
    if existing.has_verified_issuance and not incoming.has_verified_issuance:
        return "recorded issuance conflicts with an application observation"
    if existing.has_issue_date and incoming.has_issue_date:
        if (_present(existing.issued_date) and _present(incoming.issued_date)
                and existing.issued_date != incoming.issued_date):
            return "official issue dates differ"
    if existing.has_verified_issuance and incoming.has_verified_issuance and (existing.issued_month or incoming.issued_month):
        existing_month = existing.issued_month or existing.issued_date[:7]
        incoming_month = incoming.issued_month or incoming.issued_date[:7]
        if existing_month and incoming_month and existing_month != incoming_month:
            return "official issuance periods differ"
    has_identifiable_application = any(
        permit.raw.get("date_semantics") == "application_recorded_date" for permit in (existing, incoming)
    )
    if (existing.has_verified_issuance and incoming.has_verified_issuance) or has_identifiable_application:
        if (_present(existing.address) and _present(incoming.address)
                and _address_key(existing.address) != _address_key(incoming.address)):
            return "official site addresses differ"
    return None


def _status_owner(incoming: Permit, existing: Permit, observed_at: str) -> Permit:
    if not _present(incoming.status):
        return existing
    if not _present(existing.status):
        return incoming
    incoming_terminal = incoming.is_completed or incoming.is_inactive
    existing_terminal = existing.is_completed or existing.is_inactive
    if incoming_terminal != existing_terminal:
        # A report of issuance alone does not establish that the agency reopened
        # a permit with an explicit terminal status or completion date.
        return incoming if incoming_terminal else existing
    previous = _evidence(existing, "status", existing.last_seen_at).get("observed_at")
    return incoming if _timestamp(observed_at) >= _timestamp(previous) else existing


def reconcile_permit(
    incoming: Permit,
    existing: Permit | None,
    observed_at: str,
    *,
    prefer_existing_fields: bool = False,
) -> tuple[Permit | None, str | None]:
    """Return a canonical record, or a reason to keep the observation for review.

    The caller owns collection acceptance and eligibility. Compatibility means
    the observation may support the existing identity even if a different
    record supplies its primary public link.
    """
    if existing is None:
        return replace(incoming, first_seen_at=observed_at, last_seen_at=observed_at, raw=dict(incoming.raw)), None
    if problem := _conflict(incoming, existing):
        return None, problem

    older = _timestamp(observed_at) < _timestamp(existing.last_seen_at)
    same_stage = incoming.has_verified_issuance == existing.has_verified_issuance
    precision_differs = same_stage and incoming.has_issue_date != existing.has_issue_date
    keep_existing = existing.has_issue_date if precision_differs else same_stage and (prefer_existing_fields or older)
    primary, secondary = (existing, incoming) if keep_existing else (incoming, existing)
    raw = dict(primary.raw)
    evidence = {}
    updates = {}

    def keep_evidence(field: str, provider: Permit) -> None:
        known = provider.raw.get("field_evidence", {}).get(field)
        if known or provider is not primary:
            evidence[field] = _evidence(provider, field, observed_at if provider is incoming else existing.last_seen_at)

    for field in _FIELDS:
        provider = primary if _present(getattr(primary, field)) else secondary
        updates[field] = getattr(provider, field)
        if _present(updates[field]):
            keep_evidence(field, provider)
    construction_provider = primary if _present(primary.construction_type) else secondary
    updates["construction_type_source_url"] = construction_provider.construction_type_source_url

    for field, value in secondary.raw.items():
        if field not in _ORIGIN_FIELDS and not _present(raw.get(field)) and _present(value):
            raw[field] = value
            if field in _RAW_EVIDENCE_FIELDS:
                keep_evidence(field, secondary)
    for field, value in primary.raw.items():
        if field in _RAW_EVIDENCE_FIELDS and _present(value):
            keep_evidence(field, primary)

    # Keep the contractor and its reported role together.
    raw.pop("contractor_role", None)
    evidence.pop("contractor_role", None)
    name = updates["contractor"]
    for provider in (primary, secondary):
        if (name and provider.contractor and name.casefold() == provider.contractor.casefold()
                and _present(provider.raw.get("contractor_role"))):
            raw["contractor_role"] = provider.raw["contractor_role"]
            keep_evidence("contractor_role", provider)
            break

    status_owner = _status_owner(incoming, existing, observed_at) if same_stage and not precision_differs else primary
    if _present(status_owner.status):
        keep_evidence("status", status_owner)
        if status_owner is existing and incoming.status != existing.status:
            evidence["status"] = _evidence(existing, "status", existing.last_seen_at)
        elif status_owner is incoming and incoming.status != existing.status:
            evidence["status"] = _evidence(incoming, "status", observed_at)

    if evidence:
        raw["field_evidence"] = evidence
    else:
        raw.pop("field_evidence", None)
    last_seen_at = existing.last_seen_at if older else observed_at
    return replace(
        primary, permit_number=existing.permit_number,
        first_seen_at=existing.first_seen_at or observed_at, last_seen_at=last_seen_at,
        issued_date="" if primary.issued_month else primary.issued_date or secondary.issued_date,
        status=status_owner.status, raw=raw, **updates,
    ), None

from __future__ import annotations

import csv
import hashlib
import io
import json
from datetime import date, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Iterable
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from .models import Permit


_MOUNTAIN = ZoneInfo("America/Denver")
_SCHEMA_VERSION = 1
_EVENT_COLUMNS = (
    "event_id", "permit_key", "field", "previous_value", "new_value",
    "observed_at", "official_event_date", "change_type", "evidence",
)
_OFFICIAL_FACTS = ("permit_type", "building_use", "units", "valuation", "contractor", "inspection_result")
_APPLICATION_STAGES = {
    "APPLICATION": "application",
    "APPROVED": "review_approved",
    "READY_TO_ISSUE": "ready_to_issue",
    "PERMIT_REVIEW": "under_review",
}
_STATUS_STAGES = {
    "returned for correction": "correction_required",
    "under review": "under_review",
    "under plan review": "under_review",
    "approved": "review_approved",
    "ready for issuance": "ready_to_issue",
    "ready to issue": "ready_to_issue",
    "inspection scheduled": "inspection_scheduled",
    "inspection": "inspection",
    "inspections": "inspection",
    "inspected": "inspection",
    "inspection passed": "inspection",
    "inspection failed": "inspection",
    "complete": "completed",
    "completed": "completed",
    "finaled": "completed",
    "finalized": "completed",
    "project complete": "completed",
    "certificate of occupancy issued": "completed",
    "closed": "closed",
    "expired": "expired",
    "withdrawn": "withdrawn",
    "void": "void",
    "revoked": "revoked",
    "canceled": "canceled",
    "cancelled": "canceled",
    "suspended": "suspended",
}
_TERMINAL = {"completed", "closed", "expired", "withdrawn", "void", "revoked", "canceled", "suspended"}
_STAGE_DATES = {
    "application": "application_date",
    "review_approved": "review_date",
    "issued": "issue_date",
    "inspection": "inspection_date",
    "completed": "completion_date",
    "closed": "closure_date",
    "withdrawn": "closure_date",
    "void": "closure_date",
    "revoked": "closure_date",
    "canceled": "closure_date",
}
_EVIDENCE_FIELDS = {"application_date": "application_recorded_date", "issue_date": "issued_date"}


def _day(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        return None
    return value if parsed.isoformat() == value else None


def _timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise ValueError("Permit observation timestamps need a timezone offset")
    return parsed


def _status(value: str | None) -> str:
    return " ".join((value or "").casefold().split())


def permit_lifecycle(permit: Permit) -> dict:
    """Expose source-supported date-only facts and stage separately from publication state."""
    raw = permit.raw
    issue = _day(permit.issued_date) if permit.has_issue_date else None
    application = _day(raw.get("application_recorded_date"))
    application_semantics = raw.get("date_semantics") == "application_recorded_date"
    if not application and application_semantics:
        application = _day(permit.issued_date)
    dates = {
        "application_date": application,
        "review_date": _day(raw.get("review_date")),
        "issue_date": issue,
        "inspection_date": _day(raw.get("inspection_date")),
        "completion_date": _day(raw.get("completion_date")),
        "closure_date": _day(raw.get("closure_date")),
    }
    reported_stage = _STATUS_STAGES.get(_status(permit.status))
    verified_issuance = bool(issue or permit.issued_month)
    if verified_issuance or application_semantics:
        kind = "building_permit" if verified_issuance else "building_application"
        if reported_stage in _TERMINAL:
            stage = reported_stage
        elif dates["closure_date"]:
            stage = "closed"
        elif dates["completion_date"]:
            stage = "completed"
        elif verified_issuance:
            stage = reported_stage if reported_stage in {"inspection", "inspection_scheduled"} else "issued"
        else:
            stage = reported_stage or _APPLICATION_STAGES.get(raw.get("lead_stage"), "application")
    else:
        kind = "planning" if raw.get("lead_stage") == "PLANNING" else "project_activity"
        stage = kind
    return {
        "record_kind": kind,
        "official_status": permit.status,
        "normalized_stage": stage,
        "inspection_result": raw.get("inspection_result"),
        **dates,
    }


def _source_link(url: object) -> bool:
    if not isinstance(url, str):
        return False
    try:
        parsed = urlsplit(url)
    except ValueError:
        return False
    return parsed.scheme in {"http", "https"} and bool(parsed.hostname)


def _evidence(permit: Permit, fields: Iterable[str], observed_at: str) -> dict:
    overrides = permit.raw.get("field_evidence") or {}
    evidence = {}
    for field in fields:
        key = _EVIDENCE_FIELDS.get(field, field)
        entry = overrides.get(key) or overrides.get(field) or {}
        url = entry.get("source_url") or permit.source_url
        if _source_link(url):
            evidence[field] = {
                "source_url": url,
                "observed_at": entry.get("observed_at") or permit.last_seen_at or observed_at,
            }
            for detail in ("file_sha256", "report_page", "source_edition"):
                if value := entry.get(detail) or permit.raw.get(detail):
                    evidence[field][detail] = value
    return evidence


def _facts(permit: Permit, dates: dict) -> dict:
    values = {name: getattr(permit, name) for name in _OFFICIAL_FACTS if name != "inspection_result"}
    values["inspection_result"] = dates["inspection_result"]
    return values


def _change_rows(previous: Permit, accepted: Permit, observed_day: str, correction: str | None):
    old = permit_lifecycle(previous)
    new = permit_lifecycle(accepted)
    previous_stage = old["normalized_stage"]
    next_stage = new["normalized_stage"]
    if old["record_kind"] not in {"building_permit", "building_application"}:
        return
    if new["record_kind"] not in {"building_permit", "building_application"}:
        return
    if correction == "local_mapping_correction":
        for field in ("classification", "qualifies"):
            before, after = getattr(previous, field), getattr(accepted, field)
            if before != after:
                yield field, before, after, None, correction, ("permit_type",)
        return
    previous_day = (_timestamp(previous.last_seen_at).astimezone(_MOUNTAIN).date().isoformat()
                    if previous.last_seen_at else None)
    if previous_stage != next_stage:
        official_field = _STAGE_DATES.get(next_stage)
        official_date = new.get(official_field)
        if official_date and official_date > observed_day:
            official_date = None
        status_supports_stage = _STATUS_STAGES.get(_status(accepted.status)) == next_stage
        date_supports_stage = (
            official_date and official_date != old.get(official_field)
            and (not previous_day or official_date >= previous_day or correction == "official_correction")
        )
        if status_supports_stage or date_supports_stage:
            before = {"stage": previous_stage, "status": previous.status}
            after = {"stage": next_stage, "status": accepted.status}
            fields = ["status"] if status_supports_stage else []
            if official_date:
                fields.append(official_field)
            yield "lifecycle", before, after, official_date, correction or "official_transition", fields
    elif _status(previous.status) and _status(accepted.status) and _status(previous.status) != _status(accepted.status):
        yield "official_status", previous.status, accepted.status, None, correction or "official_update", ("status",)

    new_facts = _facts(accepted, new)
    for field, before in _facts(previous, old).items():
        after = new_facts[field]
        if before not in (None, "") and after not in (None, "") and before != after:
            yield field, before, after, None, correction or "official_update", (field,)

    for field in ("application_date", "review_date", "issue_date", "completion_date", "closure_date"):
        before, after = old[field], new[field]
        if before and after and before != after:
            yield field, before, after, None, correction or "official_update", (field,)

    # A previously blank date is often newly available evidence about an older
    # record. Log an inspection separately only if it postdates the prior
    # accepted observation and already occurred by the current observation.
    inspection = new["inspection_date"]
    if inspection and inspection != old["inspection_date"] and next_stage not in {"inspection", "inspection_scheduled"} and previous_day:
        if previous_day < inspection <= observed_day:
            yield "inspection_date", old["inspection_date"], inspection, inspection, correction or "official_update", ("inspection_date",)


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", delete=False, mode="w", encoding="utf-8", newline="") as file:
        temporary = Path(file.name)
        try:
            file.write(content)
            file.close()
            temporary.chmod(0o644)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def _json(payload: dict) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def _csv_cell(value):
    if isinstance(value, (dict, list, bool)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def _event_csv(events: list[dict]) -> str:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=_EVENT_COLUMNS)
    writer.writeheader()
    writer.writerows({field: _csv_cell(value) for field, value in event.items()} for event in events)
    return output.getvalue()


class PermitEventLedger:
    def __init__(self, path: Path, events: list[dict]):
        self.path = path
        self.events = events
        self._last_by_field = {(event["permit_key"], event["field"]): event for event in events}
        self._saved_count = len(events)

    @classmethod
    def load(cls, path: Path) -> PermitEventLedger:
        if not path.exists():
            return cls(path, [])
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload.get("schema_version") != _SCHEMA_VERSION or not isinstance(payload.get("events"), list):
            raise ValueError("Unrecognized permit event ledger")
        events = payload["events"]
        if any(set(event) != set(_EVENT_COLUMNS) for event in events):
            raise ValueError("Permit event fields do not match the ledger schema")
        if len({event["event_id"] for event in events}) != len(events):
            raise ValueError("Duplicate event IDs in permit event ledger")
        return cls(path, events)

    def observe(
        self,
        previous: Permit | None,
        accepted: Permit,
        observed_at: str,
        *,
        historical: bool = False,
        correction: str | None = None,
    ) -> list[dict]:
        """Record changes from a verified canonical observation and its prior state."""
        if historical or previous is None or accepted.raw.get("source_kind") == "archived_issued_permit_report":
            return []
        if previous.key != accepted.key:
            raise ValueError("Permit events require the same verified permit identity")
        if correction not in {None, "official_correction", "local_mapping_correction"}:
            raise ValueError("Unrecognized permit correction type")
        observed_day = _timestamp(observed_at).astimezone(_MOUNTAIN).date().isoformat()
        added = []
        for field, before, after, official_date, change_type, fields in _change_rows(previous, accepted, observed_day, correction):
            evidence = _evidence(accepted, fields, observed_at)
            if not evidence:
                continue
            identity = (accepted.key, field)
            last = self._last_by_field.get(identity, {})
            if last.get("previous_value") == before and last.get("new_value") == after and last.get("change_type") == change_type:
                continue
            # Include the previous event ID so a genuine A → B → A → B
            # sequence has separate entries. A retry against the same prior
            # canonical state still resolves to the existing last event.
            digest = json.dumps([*identity, before, after, change_type, last.get("event_id")], sort_keys=True)
            event = {
                "event_id": hashlib.sha256(digest.encode("utf-8")).hexdigest(),
                "permit_key": accepted.key,
                "field": field,
                "previous_value": before,
                "new_value": after,
                "observed_at": observed_at,
                "official_event_date": official_date,
                "change_type": change_type,
                "evidence": evidence,
            }
            self.events.append(event)
            self._last_by_field[identity] = event
            added.append(event)
        return added

    def save(self) -> None:
        if len(self.events) != self._saved_count or not self.path.exists():
            _write(self.path, _json({"schema_version": _SCHEMA_VERSION, "events": self.events}))
            self._saved_count = len(self.events)

    def publish(self, data_dir: Path, generated_at: str, *, visible_keys: set[str]) -> None:
        events = [event for event in self.events if event["permit_key"] in visible_keys]
        events.sort(key=lambda event: (event["observed_at"], event["event_id"]), reverse=True)
        payload = {"schema_version": _SCHEMA_VERSION, "generated_at": generated_at, "events": events}
        _write(data_dir / "permit_events.json", _json(payload))
        _write(data_dir / "permit_events.csv", _event_csv(events))


def verify_publication(root: Path, previous_path: Path) -> dict:
    """Verify the new snapshot before saving it to production history."""
    state_path = root / "data" / "permit_events.json"
    data_dir = root / "public" / "data"
    public_path = data_dir / "permit_events.json"
    if not state_path.is_file() or not public_path.is_file():
        raise ValueError("The permit event store and publication are required")
    previous = PermitEventLedger.load(previous_path).events
    stored = PermitEventLedger.load(state_path).events
    if stored[:len(previous)] != previous:
        raise ValueError("Previously saved permit events were changed")
    public = PermitEventLedger.load(public_path).events
    events_by_id = {event["event_id"]: event for event in stored}
    for event in public:
        if events_by_id.get(event["event_id"]) != event:
            raise ValueError("The public ledger contains an unverified event")
        if event["permit_key"].endswith(":HOSTED-LEDGER-FIXTURE"):
            raise ValueError("The public ledger contains an isolated fixture")
    with (data_dir / "permit_events.csv").open(encoding="utf-8", newline="") as file:
        if file.read() != _event_csv(public):
            raise ValueError("Permit event JSON and CSV differ")
    return {"stored_events": len(stored), "published_events": len(public), "new_events": len(stored) - len(previous)}


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Verify the generated permit event ledger")
    parser.add_argument("previous", type=Path)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    print(json.dumps(verify_publication(args.root, args.previous)))

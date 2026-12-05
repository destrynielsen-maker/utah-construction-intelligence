"""Produce and replay nonempty event state in a temporary acceptance workspace."""
from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path

from utah_permits.models import Permit
from utah_permits.permit_events import PermitEventLedger


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("seed", "replay"))
    parser.add_argument("workspace", type=Path)
    args = parser.parse_args()
    workspace = args.workspace.resolve()
    repository = Path(__file__).resolve().parents[2]
    if workspace.is_relative_to(repository):
        parser.error("Use a temporary workspace outside the checkout for fabricated observations")

    before = Permit(
        "UT", "Provo", "HOSTED-LEDGER-FIXTURE", "2026-01-02", "New Construction", "Fixture street",
        "Isolated acceptance fixture", "https://example.invalid/permit/HOSTED-LEDGER-FIXTURE",
        status="Application",
        raw={"date_semantics": "application_recorded_date"},
    )
    issued = replace(
        before,
        issued_date="2026-01-03",
        status="Issued",
        raw={"date_semantics": "permit_issued_date", "application_recorded_date": "2026-01-02"},
    )
    ledger = PermitEventLedger.load(workspace / "permit_events.json")
    if args.phase == "seed":
        assert not ledger.events
        assert not ledger.observe(None, before, "2026-01-02T22:00:00+00:00")
        assert len(ledger.observe(before, issued, "2026-01-03T22:00:00+00:00")) == 1
    else:
        persisted, = ledger.events
        assert persisted["permit_key"] == before.key
        assert persisted["new_value"]["stage"] == "issued"
        assert persisted["official_event_date"] == "2026-01-03"
        assert not ledger.observe(before, issued, "2026-01-04T22:00:00+00:00")
        assert ledger.events == [persisted]
    ledger.save()
    print(json.dumps({"phase": args.phase, "events": len(ledger.events), "event_id": ledger.events[0]["event_id"]}))


if __name__ == "__main__":
    main()

from __future__ import annotations

import csv
import json
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from utah_permits.models import Permit
from utah_permits.permit_events import PermitEventLedger, permit_lifecycle, verify_publication


START = "2026-12-04T16:00:00+00:00"
OBSERVED = "2026-12-05T23:00:00+00:00"
REPLAYED = "2026-12-06T16:15:00+00:00"
SOURCE = "https://example.gov/building/permit-1"


def application(status: str = "Application") -> Permit:
    return Permit(
        "UT", "Provo", "FIXTURE-1", "2026-11-20", "New Construction", "100 Main St",
        "Building department fixture", SOURCE,
        status=status,
        last_seen_at=START,
        raw={"date_semantics": "application_recorded_date", "lead_stage": "APPLICATION"},
    )


def issued() -> Permit:
    return replace(
        application(),
        issued_date="2026-12-05",
        status="Permit(s) Issued",
        last_seen_at=OBSERVED,
        raw={
            "date_semantics": "permit_issued_date",
            "application_recorded_date": "2026-11-20",
            "lead_stage": "PERMITTED",
        },
    )


class PermitEventTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "data" / "permit_events.json"
        self.ledger = PermitEventLedger.load(self.path)

    def test_baseline_historical_import_and_omissions_do_not_invent_changes(self):
        old, current = application(), issued()
        self.assertEqual(self.ledger.observe(None, old, START), [])
        self.assertEqual(self.ledger.observe(old, current, OBSERVED, historical=True), [])
        archived = replace(current, raw=current.raw | {"source_kind": "archived_issued_permit_report"})
        self.assertEqual(self.ledger.observe(old, archived, OBSERVED), [])
        self.assertEqual(self.ledger.observe(old, old, OBSERVED), [])
        self.ledger.save()
        retained = PermitEventLedger.load(self.path)
        self.assertEqual(retained.events, [])

    def test_one_issuance_transition_persists_and_replay_is_idempotent(self):
        old, current = application(), issued()
        event, = self.ledger.observe(old, current, OBSERVED)
        self.assertEqual(event["field"], "lifecycle")
        self.assertEqual(event["previous_value"]["stage"], "application")
        self.assertEqual(event["new_value"]["stage"], "issued")
        self.assertEqual(event["official_event_date"], "2026-12-05")
        self.assertEqual(event["observed_at"], OBSERVED)
        self.assertEqual(event["evidence"]["issue_date"]["source_url"], SOURCE)
        self.ledger.save()
        retained = PermitEventLedger.load(self.path)
        self.assertEqual(retained.observe(old, current, REPLAYED), [])
        self.assertEqual(retained.observe(current, current, REPLAYED), [])
        self.assertEqual(retained.events, [event])

    def test_completion_status_without_date_uses_supplemental_evidence(self):
        before = issued()
        export_url = "https://example.gov/building/issued-export"
        after = replace(
            before,
            status="  Project   Complete ",
            raw=before.raw | {"field_evidence": {"status": {"source_url": export_url, "observed_at": REPLAYED, "file_sha256": "hash"}}},
        )
        event, = self.ledger.observe(before, after, REPLAYED)
        self.assertEqual(event["new_value"], {"stage": "completed", "status": "  Project   Complete "})
        self.assertIsNone(event["official_event_date"])
        self.assertEqual(event["evidence"]["status"], {
            "source_url": export_url, "observed_at": REPLAYED, "file_sha256": "hash",
        })

    def test_approval_corrections_and_reapproval_are_separate_observations(self):
        before = application("Under Review")
        approved = application("Approved")
        returned = application("Returned for Correction")
        first, = self.ledger.observe(before, approved, "2026-11-21T23:00:00+00:00")
        second, = self.ledger.observe(approved, returned, "2026-11-22T23:00:00+00:00")
        third, = self.ledger.observe(returned, approved, "2026-11-24T23:00:00+00:00")
        fourth, = self.ledger.observe(approved, returned, "2026-11-25T23:00:00+00:00")
        self.assertEqual(len({event["event_id"] for event in self.ledger.events}), 4)
        self.assertIsNone(first["official_event_date"])
        self.assertEqual(second["new_value"]["stage"], "correction_required")
        self.assertEqual(second["new_value"], fourth["new_value"])
        self.assertEqual(third["new_value"]["stage"], "review_approved")
        self.assertEqual(permit_lifecycle(returned)["application_date"], "2026-11-20")
        self.assertIsNone(permit_lifecycle(returned)["issue_date"])

    def test_inspection_and_closure_use_only_their_explicit_event_dates(self):
        before = issued()
        scheduled = replace(before, status="Inspection Scheduled", raw=before.raw | {"inspection_date": "2026-12-07"})
        inspected = replace(scheduled, status="Inspections")
        closed = replace(inspected, status="Closed", raw=inspected.raw | {"closure_date": "2026-12-08"})
        scheduling_event, = self.ledger.observe(before, scheduled, REPLAYED)
        inspection_event, = self.ledger.observe(scheduled, inspected, "2026-12-08T01:30:00+00:00")
        closure_event, = self.ledger.observe(inspected, closed, "2026-12-09T01:30:00+00:00")
        self.assertIsNone(scheduling_event["official_event_date"])
        self.assertEqual(inspection_event["official_event_date"], "2026-12-07")
        self.assertEqual(closure_event["official_event_date"], "2026-12-08")
        self.assertEqual(closure_event["new_value"]["stage"], "closed")
        self.assertIsNone(permit_lifecycle(closed)["completion_date"])

    def test_missing_or_newly_enriched_facts_and_local_mapping_do_not_create_official_events(self):
        before = replace(issued(), contractor="Builder LLC", raw=issued().raw | {"completion_date": "2026-12-05"})
        sparse = replace(before, contractor=None, raw=issued().raw, valuation=8_000)
        self.assertEqual(self.ledger.observe(before, sparse, REPLAYED), [])
        classified = replace(before, classification="OTHER", qualifies=False)
        updated = replace(classified, classification="SINGLE_FAMILY", qualifies=True)
        self.assertEqual(self.ledger.observe(classified, updated, REPLAYED), [])
        changes = self.ledger.observe(classified, updated, REPLAYED, correction="local_mapping_correction")
        self.assertEqual({event["field"] for event in changes}, {"classification", "qualifies"})
        self.assertEqual({event["change_type"] for event in changes}, {"local_mapping_correction"})

    def test_a_retrospective_completion_date_alone_is_enrichment(self):
        before = replace(issued(), issued_date="2026-11-23")
        after = replace(before, raw=before.raw | {"completion_date": "2026-12-03"})
        self.assertEqual(permit_lifecycle(after)["completion_date"], "2026-12-03")
        self.assertEqual(self.ledger.observe(before, after, REPLAYED), [])

    def test_planning_dates_and_conflicting_identity_are_never_lifecycle_transitions(self):
        before = application()
        planning = replace(before, raw={"date_semantics": "scheduled_public_hearing_date", "lead_stage": "PLANNING"})
        self.assertIsNone(permit_lifecycle(planning)["issue_date"])
        self.assertEqual(permit_lifecycle(planning)["normalized_stage"], "planning")
        self.assertEqual(self.ledger.observe(planning, issued(), OBSERVED), [])
        with self.assertRaises(ValueError):
            self.ledger.observe(before, replace(issued(), permit_number="OTHER-1"), OBSERVED)

    def test_public_csv_and_json_preserve_ids_and_respect_visible_records(self):
        event, = self.ledger.observe(application(), issued(), OBSERVED)
        second = replace(application(), permit_number="REVIEW-KEY")
        self.ledger.observe(second, replace(issued(), permit_number=second.permit_number), OBSERVED)
        out = self.root / "public" / "data"
        self.ledger.publish(out, OBSERVED, visible_keys={issued().key})
        payload = json.loads((out / "permit_events.json").read_text())
        self.assertEqual(payload["events"], [event])
        with (out / "permit_events.csv").open(newline="") as file:
            row, = csv.DictReader(file)
        self.assertEqual(row["event_id"], event["event_id"])
        self.assertEqual(row["official_event_date"], "2026-12-05")
        self.assertEqual(json.loads(row["new_value"]), event["new_value"])
        self.assertEqual(json.loads(row["evidence"]), event["evidence"])

    def test_publication_verify_preserves_existing_events_and_rejects_export_drift(self):
        event, = self.ledger.observe(application(), issued(), OBSERVED)
        self.ledger.save()
        before = self.root / "before.json"
        before.write_bytes(self.path.read_bytes())
        out = self.root / "public" / "data"
        self.ledger.publish(out, OBSERVED, visible_keys={issued().key})
        self.assertEqual(verify_publication(self.root, before), {
            "stored_events": 1, "published_events": 1, "new_events": 0,
        })
        csv_path = out / "permit_events.csv"
        csv_path.write_text(csv_path.read_text().replace(event["event_id"], "changed"), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "JSON and CSV differ"):
            verify_publication(self.root, before)


if __name__ == "__main__":
    unittest.main()

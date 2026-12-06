import csv
from dataclasses import replace
from datetime import date
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from utah_permits.dashboard import write_public_data
from utah_permits.models import Permit
from utah_permits.pipeline import _eligible_issued_keys, _failed_source_status, _successful_source_status
from utah_permits.reconcile import reconcile_permit


OBSERVED = "2026-12-06T05:49:00+00:00"
DAY = date(2026, 12, 5)


class IssuedMonthTests(unittest.TestCase):
    def setUp(self):
        self.permit = Permit(
            "UT", "Springville", "26-489", "", "New House", "749 S Harrison Dr",
            "City permit reports", "https://example.test/city-report",
            status="Issued", classification="SINGLE_FAMILY", qualifies=True,
            raw={"date_semantics": "permit_issued_month", "issued_month": "2026-11"},
        )
        self.source = SimpleNamespace(
            source="Springville permits", issuing_authority="Springville", permits=[self.permit],
            note="", source_url=self.permit.source_url, scope_id="month-report",
        )

    def test_publishes_an_issue_month_without_inventing_an_issue_date_or_feed_item(self):
        eligible = _eligible_issued_keys([self.permit], DAY)
        self.assertEqual(eligible, set())
        health = _successful_source_status(self.source, 1, None, OBSERVED, DAY)
        self.assertEqual((health["issued_records_seen"], health["project_records_seen"]), (1, 0))
        self.assertEqual((health["issuance_status"], health["freshness_status"]), ("ok", "fresh"))
        self.assertIsNone(health["newest_permit_date"])
        health["coverage_is_partial"] = True
        with TemporaryDirectory() as temp:
            public = Path(temp)
            write_public_data(public, [self.permit], [health], OBSERVED, eligible)
            data = public / "data"
            row = json.loads((data / "permits.json").read_text())["permits"][0]
            cover = next(row for row in json.loads((data / "coverage.json").read_text())["jurisdictions"]
                         if row["name"] == "Springville")
            with (data / "permits.csv").open(newline="") as file:
                exported = next(csv.DictReader(file))
            self.assertEqual(exported["issued_month"], "2026-11")
            self.assertEqual(exported["issued_date"], "")
            self.assertIsNone(row["issue_date"])
            self.assertEqual(row["record_kind"], "building_permit")
            self.assertEqual(row["normalized_stage"], "issued")
            self.assertEqual(cover["issued_records"], 1)
            self.assertEqual(cover["current_count_status"], "issue_day_unreported")
            self.assertEqual(cover["latest_issued_month"], "2026-11")
            self.assertFalse(json.loads((data / "planning.json").read_text())["projects"])

    def test_keeps_same_identity_when_a_confirmed_day_becomes_available(self):
        observed, reason = reconcile_permit(self.permit, None, OBSERVED)
        self.assertIsNone(reason)
        exact = replace(self.permit, issued_date="2026-11-28", source_url="https://example.test/exact-record",
                        raw={"date_semantics": "permit_issued_date"}, contractor="Reported builder")
        merged, reason = reconcile_permit(exact, observed, "2026-12-06T07:49:00+00:00")
        self.assertIsNone(reason)
        self.assertEqual(merged.key, self.permit.key)
        self.assertEqual(merged.first_seen_at, OBSERVED)
        self.assertEqual(merged.issued_date, "2026-11-28")
        refreshed, reason = reconcile_permit(self.permit, merged, "2026-12-06T08:49:00+00:00")
        self.assertIsNone(reason)
        self.assertEqual(refreshed.source_url, exact.source_url)
        self.assertEqual(refreshed.issued_date, "2026-11-28")
        wrong = replace(exact, issued_date="2026-10-28")
        self.assertEqual(reconcile_permit(wrong, observed, OBSERVED)[1], "official issuance periods differ")

    def test_preserves_month_history_when_the_official_source_fails(self):
        previous = _successful_source_status(self.source, 1, None, OBSERVED, DAY)
        previous["accepted_issued_keys"] = []
        collector = SimpleNamespace(name=self.source.source, issuing_authority="Springville", SCOPE_ID="month-report")
        failed = _failed_source_status(collector, ValueError("Unavailable report"), previous,
                                       {self.permit.key: self.permit}, OBSERVED, DAY)
        self.assertEqual((failed["technical_status"], failed["issuance_status"]), ("error", "error"))
        self.assertEqual((failed["freshness_status"], failed["latest_issued_month"]), ("stale", "2026-11"))
        self.assertEqual(failed["cached_records"], 1)
        self.assertEqual(failed["last_good_issued_records_seen"], 1)

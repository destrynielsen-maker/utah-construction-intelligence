from __future__ import annotations

import json
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

from utah_permits import pipeline
from utah_permits.collectors.base import CollectionResult
from utah_permits.models import Permit
from utah_permits.verify_publication import verify


class DirectSource:
    name = "Provo"
    SCOPE_ID = "verified-register"
    landing_url = "https://example.test/official-permits"

    def __init__(self, response):
        self.response = response

    def collect(self):
        if isinstance(self.response, Exception):
            raise self.response
        return CollectionResult(self.name, self.response, self.landing_url, scope_id=self.SCOPE_ID)


def permit(number: int, **overrides) -> Permit:
    initial = Permit(
        "UT", "Provo", f"TEST-{number:03d}", "2026-12-01", "New Single Family Dwelling",
        f"{number} Main St", "Fixture", f"https://example.test/permit/{number}",
        building_use="SFR", contractor="Fixture Builder", valuation=600000, status="Issued",
    )
    return replace(initial, **overrides)


class SourcePreservationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.public = self.root / "public"
        self.day = 4
        self.batch = [permit(index) for index in range(1, 101)]

    def run_collection(self, response, *, date: datetime | None = None) -> dict:
        now = date or datetime(2026, 12, self.day, 16, tzinfo=timezone.utc)
        self.day += 1
        with (
            patch.object(pipeline, "COLLECTORS", [DirectSource(response)]),
            patch.object(pipeline, "datetime", wraps=datetime) as clock,
        ):
            clock.now.return_value = now
            return pipeline.run(self.root)["sources"][0]

    def json(self, name: str, key: str):
        return json.loads((self.public / "data" / name).read_text())[key]

    def rss(self) -> dict:
        feed = self.public / "feeds" / "new-construction.xml"
        return {item.findtext("guid"): item.findtext("pubDate")
                for item in ElementTree.parse(feed).findall("./channel/item")}

    def test_new_polling_interval_refreshes_once_before_reusing_recent_health(self):
        first = self.run_collection(self.batch[:1], date=datetime(2026, 12, 4, 16, tzinfo=timezone.utc))
        self.assertIsNone(first["polling_interval_hours"])
        with patch.object(DirectSource, "interval_hours", 24, create=True):
            refreshed = self.run_collection(self.batch[:1], date=datetime(2026, 12, 4, 17, tzinfo=timezone.utc))
            self.assertEqual(refreshed["last_attempt_at"], "2026-12-04T17:00:00+00:00")
            self.assertEqual(refreshed["polling_interval_hours"], 24)
            cached = self.run_collection(RuntimeError("unexpected live request"),
                                         date=datetime(2026, 12, 4, 18, tzinfo=timezone.utc))
            self.assertEqual(cached["last_attempt_at"], refreshed["last_attempt_at"])
            self.assertEqual(cached["technical_status"], "ok")

    def test_fail_and_repeat_incomplete_reads_keep_last_complete_volume_and_rss(self):
        first = self.run_collection(self.batch)
        self.assertEqual(first["last_good_records_seen"], 100)
        self.assertEqual(first["current_issued_leads"], 100)
        original_rss = self.rss()
        original_seen = {row["key"]: row["last_seen_at"] for row in self.json("permits.json", "permits")}
        baseline = self.root / "before.json"
        baseline.write_bytes((self.root / "data" / "permits.json").read_bytes())
        responses = [RuntimeError("read failure"), self.batch[:9] + [permit(101)], self.batch[:10]]
        for response in responses:
            health = self.run_collection(response)
            self.assertEqual(health["last_good_records_seen"], 100)
            self.assertEqual(health["last_good_issued_records_seen"], 100)
            self.assertEqual(health["last_good_accepted_at"], first["last_good_accepted_at"])
            self.assertEqual(health["last_issuance_success_at"], first["last_issuance_success_at"])
            self.assertEqual(health["status"], "degraded")
            self.assertEqual(health["freshness_status"], "stale")
            self.assertEqual(health["current_issued_leads"], 100)
            self.assertEqual(health["retained_issued_leads"], 100)
            self.assertEqual(health["issued_observation_status"], "retained")
            self.assertEqual(self.rss(), original_rss)
            feed = ElementTree.parse(self.public / "feeds" / "new-construction.xml")
            self.assertTrue(all(
                "Retained from the last accepted collection" in item.findtext("description", "")
                for item in feed.findall("./channel/item")
            ))
            rows = self.json("permits.json", "permits")
            self.assertTrue(all(row["retained_issuance"] for row in rows))
            self.assertEqual({row["key"]: row["last_seen_at"] for row in rows}, original_seen)
            builder, = self.json("builders.json", "builders")
            self.assertEqual(builder["permits_90d"], 100)
            self.assertEqual(builder["retained_permits_90d"], 100)
            verify(self.root, baseline)
        recovered = self.run_collection(self.batch)
        self.assertEqual(recovered["status"], "healthy")
        self.assertEqual(recovered["retained_issued_leads"], 0)
        self.assertEqual(self.rss(), original_rss)

    def test_partial_terminal_status_and_age_out_change_final_eligibility(self):
        self.run_collection(self.batch)
        # Match an explicit withdrawal inside the incomplete official response.
        shortened = [replace(self.batch[0], status="Revoked"), *self.batch[1:10]]
        health = self.run_collection(shortened)
        self.assertEqual(health["last_good_records_seen"], 100)
        self.assertEqual(health["current_issued_leads"], 99)
        self.assertNotIn(self.batch[0].key, self.rss())
        revoked = next(row for row in self.json("permits.json", "permits") if row["key"] == self.batch[0].key)
        self.assertEqual(revoked["status"], "Revoked")
        self.assertFalse(revoked["current_collection"])
        self.assertEqual(revoked["record_stage"], "inactive")
        aged = self.run_collection(
            RuntimeError("read failure"), date=datetime(2027, 3, 3, 16, tzinfo=timezone.utc)
        )
        self.assertEqual(aged["current_issued_leads"], 0)
        self.assertEqual(self.rss(), {})
        self.assertEqual(len(self.json("permits.json", "permits")), 100)

    def test_quarantine_retains_prior_record_when_rest_of_report_is_complete(self):
        self.run_collection(self.batch)
        conflicting = [replace(self.batch[0], address="101 Other Rd"), *self.batch[1:]]
        health = self.run_collection(conflicting)
        self.assertEqual(health["status"], "healthy")
        self.assertEqual(health["review_count"], 1)
        self.assertEqual(health["review_records"][0]["key"], self.batch[0].key)
        self.assertEqual(health["current_issued_leads"], 100)
        self.assertEqual(health["retained_issued_leads"], 1)
        previous = next(row for row in self.json("permits.json", "permits") if row["key"] == self.batch[0].key)
        self.assertEqual(previous["address"], self.batch[0].address)
        self.assertTrue(previous["retained_issuance"])

    def test_direct_issuance_followed_by_status_only_official_export(self):
        self.run_collection(self.batch[:1])
        directory = self.root / "data" / "agency-exports"
        directory.mkdir()
        (directory / "provo.csv").write_text(
            "Permit,Issued,Status,Site,Type\nTEST-001,2026-12-01,Completed,1 Main St,New Single Family Dwelling\n"
        )
        (self.root / "data" / "agency-exports.json").write_text(json.dumps({"exports": [{
            "authority": "Provo", "file": "provo.csv", "source_url": "https://example.test/agency-file",
            "observed_on": "2026-12-05",
            "columns": {"permit_number": "Permit", "issued_date": "Issued", "status": "Status",
                        "address": "Site", "permit_type": "Type"},
        }]}))
        direct = self.run_collection(self.batch[:1])
        self.assertEqual(direct["current_issued_leads"], 0)
        row, = self.json("permits.json", "permits")
        self.assertEqual(row["record_stage"], "completed")
        self.assertFalse(row["current_collection"])
        self.assertEqual(self.rss(), {})

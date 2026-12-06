import unittest
from unittest.mock import patch
from datetime import date
from types import SimpleNamespace

from utah_permits.models import Permit
from utah_permits.pipeline import (
    _freshness,
    _successful_source_status,
    _failed_source_status,
    _needs_scheduled_issuance_check,
    _record_scheduled_issuance_health,
    _volume_health,
)
from utah_permits.collectors.provo import ProvoCollector


from utah_permits.collectors.base import new_session


class SourceHealthTests(unittest.TestCase):
    def test_connections_have_a_bounded_wait_without_shortening_a_document_read(self):
        session = new_session()
        with patch("requests.Session.request") as request:
            session.get("https://example.test/large-official-report", timeout=60)
            self.assertEqual(request.call_args.kwargs["timeout"], (12, 60))
            session.get("https://example.test/short-query", timeout=5)
            self.assertEqual(request.call_args.kwargs["timeout"], (5, 5))
        self.assertEqual(session.get_adapter("https://").max_retries.connect, 1)

    def test_one_scheduled_check_can_verify_a_permit_source_before_its_normal_poll(self):
        previously_checked = {
            "scope_id": "monthly",
            "issued_records_seen": 84,
            "last_issuance_success_at": "2026-12-05T19:00:00+00:00",
        }
        self.assertTrue(_needs_scheduled_issuance_check(previously_checked, True))
        self.assertFalse(_needs_scheduled_issuance_check(previously_checked, False))
        self.assertFalse(_needs_scheduled_issuance_check({"project_records_seen": 8}, True))

        scheduled_time = "2026-12-05T21:37:00+00:00"
        checked = dict(previously_checked)
        _record_scheduled_issuance_health(checked, previously_checked, True, scheduled_time)
        self.assertEqual(checked["last_scheduled_issuance_success_at"], scheduled_time)
        self.assertFalse(_needs_scheduled_issuance_check(checked, True))

        failed = {"scope_id": "monthly", "last_issuance_success_at": scheduled_time}
        _record_scheduled_issuance_health(failed, checked, True, "2026-12-07T21:37:00+00:00")
        self.assertEqual(failed["last_scheduled_issuance_success_at"], scheduled_time)
        self.assertEqual(failed["last_scheduled_issuance_attempt_at"], "2026-12-07T21:37:00+00:00")

    def test_provo_uses_live_mapserver(self):
        self.assertEqual(
            ProvoCollector.layer_url,
            "https://gispublicweb.provo.gov/arcgis/rest/services/DevServ/CurrentProjects/MapServer/1",
        )
        self.assertTrue(ProvoCollector.query_url.endswith("/MapServer/1/query"))

    def test_freshness_is_source_specific(self):
        status, age, threshold = _freshness("Provo", "2026-08-18", date(2026, 8, 24))
        self.assertEqual((status, age, threshold), ("fresh", 6, 10))
        status, age, threshold = _freshness("Provo", "2026-08-01", date(2026, 8, 24))
        self.assertEqual((status, age, threshold), ("stale", 23, 10))

    def test_volume_drop_detection(self):
        self.assertEqual(_volume_health(900, 1000)[0], "normal")
        self.assertEqual(_volume_health(400, 1000)[0], "warning")
        self.assertEqual(_volume_health(100, 1000)[0], "degraded")

    def test_success_status_marks_stale(self):
        p = Permit(
            state="UT",
            jurisdiction="Orem",
            permit_number="1",
            issued_date="2026-06-01",
            permit_type="New Single Family",
            address="1 Main St",
            source_name="test",
            source_url="https://example.test",
        )
        result = SimpleNamespace(source="Orem", permits=[p], source_url="https://example.test", note="test")
        health = _successful_source_status(
            result,
            qualified_count=1,
            previous=None,
            generated_at="2026-08-24T17:00:00+00:00",
            as_of=date(2026, 8, 24),
        )
        self.assertEqual(health["status"], "stale")
        self.assertEqual(health["technical_status"], "ok")
        self.assertEqual(health["newest_permit_date"], "2026-06-01")

    def test_failed_source_reports_cached_data(self):
        p = Permit(
            state="UT",
            jurisdiction="Provo",
            permit_number="P1",
            issued_date="2026-08-20",
            permit_type="New Residential",
            building_use="SFR",
            address="1 Center St",
            source_name="test",
            source_url="https://example.test",
        )
        existing = {p.key: p}
        previous = {
            "source": "Provo",
            "records_seen": 100,
            "last_success_at": "2026-08-23T17:00:00+00:00",
        }
        health = _failed_source_status(
            ProvoCollector(),
            RuntimeError("test failure"),
            previous,
            existing,
            "2026-08-24T17:00:00+00:00",
            date(2026, 8, 24),
        )
        self.assertEqual(health["status"], "degraded")
        self.assertTrue(health["cached_data_available"])
        self.assertEqual(health["cached_records"], 1)
        self.assertEqual(health["last_success_at"], "2026-08-23T17:00:00+00:00")

    def test_planning_date_does_not_make_old_issuance_look_fresh(self):
        issued = Permit("UT", "Orem", "1", "2026-06-01", "New Single Family", "1 Main St", "test", "https://example.test")
        hearing = Permit("UT", "Orem", "PLAN-1", "2026-08-31", "Planning Review", "1 Main St", "test", "https://example.test",
                         raw={"date_semantics": "planning_agenda_date", "lead_stage": "PLANNING"})
        result = SimpleNamespace(source="Orem", permits=[issued, hearing], source_url="https://example.test", note="")
        health = _successful_source_status(result, 1, None, "2026-08-24T17:00:00+00:00", date(2026, 8, 24))
        self.assertEqual(health["newest_permit_date"], "2026-06-01")
        self.assertEqual(health["latest_project_date"], "2026-08-31")
        self.assertEqual(health["status"], "stale")

    def test_reading_a_project_snapshot_does_not_refresh_actual_project_dates(self):
        history = Permit("UT", "American Fork", "C-1", "2026-06-30", "New Residential", "1 Main St", "test", "https://example.test",
                         raw={"lead_stage": "CONSTRUCTION", "date_semantics": "construction_status_date"})
        snapshot = Permit("UT", "American Fork", "P-1", "2026-12-03", "Planning Review", "2 Main St", "test", "https://example.test",
                          raw={"lead_stage": "PLANNING", "date_semantics": "source_snapshot_date"})
        report = SimpleNamespace(source="American Fork", permits=[history, snapshot], source_url="https://example.test", note="")
        health = _successful_source_status(report, 1, None, "2026-12-03T18:00:00+00:00", date(2026, 12, 3))
        self.assertEqual(health["status"], "stale")
        self.assertEqual(health["latest_project_date"], "2026-06-30")
        self.assertEqual(health["latest_construction_date"], "2026-06-30")
        self.assertEqual(health["project_snapshot_date"], "2026-12-03")


if __name__ == "__main__":
    unittest.main()

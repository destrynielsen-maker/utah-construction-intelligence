import csv
import json
from pathlib import Path
import tempfile
import unittest

from utah_permits.public_contract import mountain_date, write_csv
from utah_permits.dashboard import write_public_data
from utah_permits.models import Permit
from utah_permits.pipeline import _eligible_issued_keys


class PublicContractTests(unittest.TestCase):
    def test_publication_day_keeps_mountain_calendar_at_utc_midnight_and_dst(self):
        cases = {
            "2026-12-06T01:00:00+00:00": "2026-12-05",
            "2026-03-08T06:59:59+00:00": "2026-03-07",
            "2026-03-08T07:00:00+00:00": "2026-03-08",
            "2026-07-08T06:00:00+00:00": "2026-07-08",
        }
        for timestamp, expected in cases.items():
            with self.subTest(timestamp=timestamp):
                self.assertEqual(mountain_date(timestamp).isoformat(), expected)

    def test_csv_round_trip_preserves_dates_ids_and_nulls_and_escapes_formulae(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "permit.csv"
            fields = ("permit_number", "issued_date", "inspection_status", "project_name", "current_collection")
            write_csv(path, [{"permit_number": "00012", "issued_date": "2026-07-07", "inspection_status": None,
                              "project_name": "=1+2", "current_collection": False}], fields)
            with path.open(newline="", encoding="utf-8") as handle:
                row = next(csv.DictReader(handle))
            self.assertEqual(tuple(row), fields)
            self.assertEqual(list(row.values()), ["00012", "2026-07-07", "", "'=1+2", "false"])

    def test_one_mountain_window_and_separate_application_csv(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            permits = [
                Permit("UT", "Provo", "OLD", "2026-09-05", "New construction", "1 Main", "City", "https://www.provo.gov/",
                       contractor="Exact Contractor Name", qualifies=True),
                Permit("UT", "Provo", "CURRENT", "2026-09-06", "New construction", "2 Main", "City", "https://www.provo.gov/",
                       contractor="Exact Contractor Name", qualifies=True),
                Permit("UT", "Provo", "FUTURE", "2026-12-06", "New construction", "3 Main", "City", "https://www.provo.gov/",
                       qualifies=True),
                Permit("UT", "Provo", "APP", "2024-08-23", "Building", "4 Main", "City", "https://www.provo.gov/",
                       status="Returned for Correction", raw={"date_semantics": "application_recorded_date"}),
            ]
            wall_time = "2026-12-06T01:00:00+00:00"
            current = _eligible_issued_keys(permits, mountain_date(wall_time))
            self.assertEqual(current, {"UT:PROVO:CURRENT"})
            write_public_data(root, permits, [], wall_time, current)
            published = json.loads((root / "data" / "permits.json").read_text())
            builders = json.loads((root / "data" / "builders.json").read_text())
            self.assertEqual(published["as_of_date"], "2026-12-05")
            self.assertEqual(builders["as_of_date"], published["as_of_date"])
            self.assertEqual(builders["builders"][0]["permits_90d"], 1)
            self.assertEqual([row["issue_date"] for row in published["permits"] if row["current_collection"]],
                             ["2026-09-06"])
            with (root / "data" / "applications.csv").open(newline="", encoding="utf-8") as handle:
                row = next(csv.DictReader(handle))
            self.assertEqual(row["permit_number"], "APP")
            self.assertEqual(row["issued_date"], "")
            self.assertEqual(row["activity_date"], "2024-08-23")
            self.assertEqual(row["normalized_stage"], "correction_required")

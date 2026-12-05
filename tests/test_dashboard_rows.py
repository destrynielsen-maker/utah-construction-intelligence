import unittest

from utah_permits.dashboard import _dashboard_row
from utah_permits.models import Permit


class DashboardRowTests(unittest.TestCase):
    def test_legacy_area_and_its_evidence_make_it_into_export_rows(self):
        report = "https://www.ogdencity.gov/example.pdf#page=2"
        clinic_source = "https://www.va.gov/example"
        examples = (
            ("Ogden", "BLDC003679-2026", 9000, {}, report),
            ("South Salt Lake", "CBP26-414", 112000, {
                "work_classification": "New medical clinic",
                "corroborating_url": clinic_source,
            }, clinic_source),
        )
        for jurisdiction, number, area, supporting, source in examples:
            with self.subTest(number=number):
                permit = Permit(
                    "UT", jurisdiction, number, "2026-10-15", "Commercial building", "1 Main Street", "Agency report",
                    report, project_name="Test project", raw={
                        "square_feet": area, "contractor_role": "General contractor",
                        "date_semantics": "permit_issued_date", **supporting,
                    },
                )
                row = _dashboard_row(permit, {permit.key})
                self.assertEqual(row["square_footage"], area)
                self.assertEqual(row["square_footage_source_url"], source)
                self.assertEqual(row["source_url"], report)
                self.assertEqual(row["project_name"], "Test project")
                self.assertEqual(row["contractor_role"], "General contractor")
                self.assertEqual(row["issue_date"], "2026-10-15")
                self.assertIsNone(row["activity_date"])

    def test_nonissuance_dates_keep_their_original_meaning(self):
        cases = (
            ("application_recorded_date", "APPLICATION", "building_application"),
            ("scheduled_public_hearing_date", "PLANNING", "planning"),
            ("source_snapshot_date", "CONSTRUCTION", "project_activity"),
        )
        for date_type, stage, kind in cases:
            with self.subTest(date_type=date_type):
                permit = Permit(
                    "UT", "Provo", "P-1", "2026-09-10", "Project", "1 Main Street", "Agency",
                    "https://www.provo.gov/example", raw={"lead_stage": stage, "date_semantics": date_type},
                )
                row = _dashboard_row(permit, set())
                self.assertIsNone(row["issue_date"])
                self.assertIsNone(row["square_footage"])
                self.assertEqual(row["activity_date"], "2026-09-10")
                self.assertEqual(row["activity_date_type"], date_type)
                self.assertEqual(row["record_kind"], kind)

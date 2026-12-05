from __future__ import annotations

import unittest
from datetime import date
from hashlib import sha256
from unittest.mock import Mock, patch

from utah_permits.collectors.south_salt_lake import SouthSaltLakeCollector
from utah_permits.models import Permit
from utah_permits.pipeline import _needs_coverage_metadata


class SouthSaltLakeReportCoverageTests(unittest.TestCase):
    def collect(self, months):
        collector = SouthSaltLakeCollector()
        index = Mock(url=collector.landing_url, text="".join(
            f'<a href="/ArchiveCenter/ViewFile/Item/{index}">Building Permits Issued - {month:%B %Y} (PDF)</a>'
            for index, month in enumerate(months, 1)
        ))
        files = SomeReports(collector.landing_url, index)
        with patch.object(collector, "parse_report", side_effect=issued_pdf_rows):
            return collector.collect(files, today=date(2026, 12, 5))

    def test_verified_printed_period_is_separate_from_requested_window_and_issue_dates(self):
        months = [date(2026, 8, 31), date(2026, 9, 30), date(2026, 10, 31)]
        result = self.collect(months)
        coverage = result.coverage_metadata
        self.assertEqual(result.scope_id, "city-monthly-issued-reports-v1")
        self.assertEqual(len(result.permits), 3)
        self.assertEqual(max(permit.issued_date for permit in result.permits), "2026-10-05")
        self.assertEqual(coverage["requested_coverage_start"], "2026-09-06")
        self.assertEqual(coverage["requested_coverage_end"], "2026-12-05")
        self.assertEqual(coverage["verified_coverage_start"], "2026-08-01")
        self.assertEqual(coverage["verified_coverage_end"], "2026-10-31")
        self.assertTrue(coverage["coverage_is_partial"])
        self.assertIn("2026-11-01 through 2026-12-05", coverage["coverage_scope_note"])
        self.assertEqual(coverage["raw_source_rows"], 3)
        self.assertEqual(coverage["report_periods"][0], {
            "period_start": "2026-10-01", "period_end": "2026-10-31",
            "source_url": "https://sslc.gov/ArchiveCenter/ViewFile/Item/3",
            "pdf_sha256": sha256(b"%PDF-3").hexdigest(), "reported_total": 1, "unique_issued": 1,
        })

    def test_disjoint_reports_keep_individual_periods_without_claiming_the_gap(self):
        result = self.collect([date(2026, 8, 31), date(2026, 10, 31), date(2026, 11, 30)])
        coverage = result.coverage_metadata
        self.assertIsNone(coverage["verified_coverage_start"])
        self.assertIsNone(coverage["verified_coverage_end"])
        self.assertTrue(coverage["coverage_is_partial"])
        self.assertEqual(len(coverage["report_periods"]), 3)
        self.assertIn("2026-09-06 through 2026-09-30", coverage["coverage_scope_note"])
        self.assertIn("2026-12-01 through 2026-12-05", coverage["coverage_scope_note"])

    def test_metadata_refresh_is_only_needed_after_a_successful_check_without_periods(self):
        collector = SouthSaltLakeCollector()
        legacy_check = {"technical_status": "ok", "issuance_status": "ok", "report_periods": None}
        self.assertTrue(_needs_coverage_metadata(collector, legacy_check))
        self.assertFalse(_needs_coverage_metadata(collector, {**legacy_check, "report_periods": [{"reported_total": 1}]}))
        self.assertFalse(_needs_coverage_metadata(collector, {**legacy_check, "technical_status": "error"}))
        self.assertFalse(_needs_coverage_metadata(collector, {**legacy_check, "issuance_status": "incomplete"}))
        self.assertFalse(_needs_coverage_metadata(object(), legacy_check))


class SomeReports:
    def __init__(self, landing_url, index):
        self.landing_url = landing_url
        self.index = index

    def get(self, url, timeout):
        return self.index if url == self.landing_url else Mock(url=url, content=b"%PDF-" + url.rsplit("/", 1)[-1].encode())


def issued_pdf_rows(content, url, month):
    issued = month.replace(day=5).isoformat()
    return [Permit("UT", "South Salt Lake", f"BP26-{month.month}", issued, "Commercial Building Permit",
                   "123 Main St", "official city report", url, status="Issued")]

from datetime import date
from unittest import TestCase

from utah_permits.collectors.springville_issued import SpringvilleIssuedCollector


PERIOD = date(2026, 11, 1)
REPORT = "https://drive.google.com/file/d/1Wnv8pwrGDr50jzwbN11I5lV93ecTYQ1x/view"


def header(category):
    return [(value, index * 25) for index, value in enumerate(
        [category, "Contractor", "Address", "Valuation", "Permit", "#"]
    )]


def entry(number, address, contractor):
    return [("1", 18), ("Example party", 46), (contractor, 192.7), (address, 320.4),
            ("$", 447), ("340,500.00", 465), (number, 523)]


def report_lines():
    return [
        (1, [("Springville City Building Permits", 180)]),
        (1, [("November 2026", 210)]),
        (1, header("Residential-New Single Family")),
        (1, entry("26-123", "749 S Example Dr", "Example Construction")),
        (1, header("Residential-Twin/ADU/Townhouse")),
        (1, entry("26-124", "748 S Example Dr", "owner builder")),
        (2, entry("26-125", "overlapping printed columns", "Example Construction")),
        (2, [("Total Permits Issued:", 343), ("3", 521)]),
    ]


class SpringvilleIssuedReportTests(TestCase):
    def test_month_evidence_and_numbered_permits(self):
        result = SpringvilleIssuedCollector.parse_lines(report_lines(), REPORT, PERIOD, "source-sha")
        self.assertEqual(result.reported_count, 3)
        self.assertEqual(result.held, {"26-125": "Printed contractor and site address overlap on page 2"})
        standard, mixed = result.records
        self.assertEqual(standard.key, "UT:SPRINGVILLE:26-123")
        self.assertEqual((standard.status, standard.issued_date, standard.has_issue_date), ("Issued", "", False))
        self.assertEqual(standard.raw["issued_month"], "2026-11")
        self.assertEqual(standard.raw["date_semantics"], "permit_issued_month")
        self.assertEqual(standard.raw["publication_scope"], "month_only")
        self.assertEqual(standard.raw["source_file_sha256"], "source-sha")
        self.assertEqual(standard.source_url, REPORT + "#page=1")
        self.assertEqual((standard.classification, standard.qualifies), ("SINGLE_FAMILY", True))
        self.assertEqual((standard.address, standard.valuation), ("749 S Example Dr", 340500))
        self.assertEqual(standard.contractor, "Example Construction")
        self.assertEqual(standard.raw["contractor_role"], "Contractor (city report)")
        self.assertIsNone(standard.project_name)
        self.assertEqual((mixed.classification, mixed.qualifies), ("OTHER", False))
        self.assertIsNone(mixed.contractor)

    def test_inconsistent_count_month_and_identity_fail_closed(self):
        cases = [
            (date(2026, 10, 1), report_lines(), "reporting month"),
            (PERIOD, report_lines()[:-2] + [report_lines()[-1]], "count did not reconcile"),
            (PERIOD, report_lines()[:6] + [report_lines()[3], report_lines()[-1]], "repeats permit number"),
        ]
        for period, lines, message in cases:
            with self.subTest(message=message), self.assertRaisesRegex(RuntimeError, message):
                SpringvilleIssuedCollector.parse_lines(lines, REPORT, period, "source-sha")

    def test_official_folder_discovery_uses_closed_report_months(self):
        november = "1Wnv8pwrGDr50jzwbN11I5lV93ecTYQ1x"
        december = "1T18nJpvtxdNbuPkIPRzpylhFBQij6dr5"
        html = f"""
            <table>
              <tr role="row" data-id="{november}"><td><div data-tooltip="November file"><span>
              2026 11  November 2026 Springville Building Permits monthly report.pdf</span></div></td></tr>
              <tr role="row" data-id="{december}"><td><div data-tooltip="December file"><span>
              2026 12 December 2026 Springville Building Permits monthly report.pdf</span></div></td></tr>
            </table>
        """
        entries = SpringvilleIssuedCollector.folder_entries(html)
        periods = SpringvilleIssuedCollector.list_reports(entries, date(2026, 12, 1), 2026)
        self.assertEqual(periods, {PERIOD: november})
        with self.assertRaisesRegex(RuntimeError, "consistent month"):
            SpringvilleIssuedCollector.list_reports({
                "2026 11 October 2026 Springville Building Permits monthly report.pdf": november,
            }, date(2026, 12, 1), 2026)

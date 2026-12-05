from __future__ import annotations

from datetime import date
from decimal import Decimal
from unittest import TestCase

from utah_permits.classify import classify_permit
from utah_permits.collectors.logan import HEADER, LoganIssuedCollector


REPORT_URL = "https://www.loganutah.gov/departments/comdev/building/Sept%202026.pdf"
PERIOD = date(2026, 9, 1)


def fixture_rows():
    # Standalone illustrative rows use the city's column layout and mixed unit counting.
    return [
        (1, ("LOGAN CITY BUILDING PERMIT MONTHLY REPORT - SEPTEMBER 2026",) + ("",) * 9),
        (1, HEADER),
        (1, ("2026-00000010", "C-BLDG NEW", "09/14/26", "New Store", "05-200-0001",
             "100 N 100 W", "", "10,000", "Test Issued To", "$1,000.00")),
        (1, ("2026-00000011", "C-BLDG NEW", "09/14/26", "Pool (Test Apartments)", "05-200-0002",
             "200 N 100 W", "", "100", "Test Pool Company", "$200.00")),
        (1, ("TOTAL", "2", "", "", "", "", "", "10,100", "", "$1,200.00")),
        (1, ("2026-00000012", "R-BLDG SINGLE FAMILY ATTACHED", "09/12/26", "Test 2Plex",
             "05-200-0003", "300 N Main St Unit A", "1", "1,500", "Test Land Company", "$300.00")),
        (2, ("LOGAN CITY BUILDING PERMIT MONTHLY REPORT - SEPTEMBER 2026",) + ("",) * 9),
        (2, HEADER),
        (2, ("2026-00000012", "R-BLDG SINGLE FAMILY ATTACHED", "09/12/26", "Test 2Plex",
             "05-200-0003", "300 N Main St Unit B", "1", "1,500", "Test Land Company", "$300.00")),
        (2, ("2026-00000013", "R-BLDG SINGLE FAMILY ATTACHED", "09/13/26", "Test Townhomes",
             "05-200-0004", "400 N Main St", "5", "7,500", "Test Land Company", "$500.00")),
        (2, ("2026-00000014", "R-BLDG Single Family Detached", "06/09/26", "Test House",
             "05-200-0005", "500 N Main St", "1", "2,000", "Test Land Company", "$100.00")),
        (2, ("TOTAL", "8", "", "", "", "", "8", "12,500", "", "$1,200.00")),
        (2, ("GRAND TOTAL", "10", "", "", "", "", "8", "22,600", "", "$2,400.00")),
    ]


class LoganCollectorTests(TestCase):
    def test_permit_identity_child_addresses_and_period_proof(self):
        month = LoganIssuedCollector.parse_cells(fixture_rows(), REPORT_URL, PERIOD, "sha")
        self.assertEqual((month.table_rows, month.reported_total), (6, 10))
        self.assertEqual(month.reported_valuation, Decimal("2400"))
        self.assertEqual(month.held, {"2026-00000014": "Printed issue date outside the report month"})
        rows = {record.permit_number: classify_permit(record) for record in month.records}
        self.assertEqual(len(rows), 4)
        self.assertTrue(rows["2026-00000010"].qualifies)
        self.assertFalse(rows["2026-00000011"].qualifies)
        duplex = rows["2026-00000012"]
        self.assertEqual((duplex.units, duplex.apn), (2, "05-200-0003"))
        self.assertEqual(duplex.classification, "MULTIFAMILY")
        self.assertEqual([row["address"] for row in duplex.raw["unit_rows"]],
                         ["300 N Main St Unit A", "300 N Main St Unit B"])
        self.assertIsNone(duplex.valuation)
        self.assertIsNone(duplex.raw.get("square_footage"))
        self.assertIsNone(duplex.contractor)
        self.assertIsNone(duplex.status)
        self.assertTrue(duplex.has_issue_date)
        self.assertEqual(duplex.raw["reported_party_role"], "Issued To (city report)")
        self.assertEqual(duplex.raw["source_file_sha256"], "sha")
        self.assertEqual(duplex.raw["unit_rows"][1]["source_url"], REPORT_URL + "#page=2")
        self.assertTrue(all(row.raw["publication_scope"] == "historical" for row in rows.values()))

    def test_disagreement_in_a_repeated_permit_stays_in_review(self):
        rows = fixture_rows()
        page, row = rows[8]
        rows[8] = (page, row[:5] + ("300 N Main St Unit A",) + row[6:])
        month = LoganIssuedCollector.parse_cells(rows, REPORT_URL, PERIOD, "sha")
        self.assertIn("2026-00000012", month.held)
        self.assertNotIn("2026-00000012", {permit.permit_number for permit in month.records})

    def test_report_count_and_valuation_must_reconcile(self):
        for change in (("9", "$2,400.00"), ("10", "$2,401.00")):
            rows = fixture_rows()
            rows[-1] = (2, ("GRAND TOTAL", change[0], "", "", "", "", "8", "22,600", "", change[1]))
            with self.subTest(change=change), self.assertRaisesRegex(RuntimeError, "total"):
                LoganIssuedCollector.parse_cells(rows, REPORT_URL, PERIOD, "sha")

    def test_report_discovery_stays_within_official_sources_and_closed_months(self):
        html = """
            <base href="https://www.loganutah.gov/">
            <h3 class="docs-toggle">Building Permit Monthly Reports</h3>
            <div><ul class="file-group">
                <li><a href="departments/comdev/building/Sept%202026.pdf">September 2026</a></li>
                <li><a href="https://example.com/departments/comdev/building/Oct.pdf">October 2026</a></li>
                <li><a href="departments/comdev/building/Dec.pdf">December 2026</a></li>
            </ul></div>
        """
        self.assertEqual(LoganIssuedCollector.report_links(html, LoganIssuedCollector.landing_url, date(2026, 12, 5)),
                         [(PERIOD, REPORT_URL)])

from __future__ import annotations

from datetime import date
from decimal import Decimal
from unittest import TestCase
from unittest.mock import Mock, patch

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

    def test_archive_formats_preserve_explicit_issue_date_and_permit_identity(self):
        rows = fixture_rows()
        older_header = ("PERMIT", "CLASSIFICATION", "ISSUED", *HEADER[3:])
        rows[1] = (1, older_header)
        rows[5] = (1, ("2026- 00000012", "R-BLDG SFD ATT - Single Family", "12-Sep-2026",
                         *rows[5][1][3:]))
        rows[8] = (2, ("2026-00000012", "R-BLDG SFD ATT - Single Family", "12-Sep-26",
                         *rows[8][1][3:]))
        rows[9] = (2, (*rows[9][1][:2], "September 13, 2026", *rows[9][1][3:7], "N/A", *rows[9][1][8:]))
        month = LoganIssuedCollector.parse_cells(rows, REPORT_URL, PERIOD, "sha")
        grouped, townhomes = month.records[2:]
        self.assertEqual((grouped.permit_number, grouped.issued_date, grouped.units),
                         ("2026-00000012", "2026-09-12", 2))
        self.assertEqual(grouped.raw["logan_new_building_category"], "MULTIFAMILY")
        self.assertEqual(townhomes.issued_date, "2026-09-13")
        self.assertIsNone(townhomes.raw["square_footage"])
        rows[1] = (1, ("PERMIT", "CLASSIFICATION", "DATE", *HEADER[3:]))
        with self.assertRaisesRegex(RuntimeError, "outside the recognized permit table"):
            LoganIssuedCollector.parse_cells(rows, REPORT_URL, PERIOD, "sha")

    def test_older_classification_requires_physical_building_evidence(self):
        rows = fixture_rows()
        for index, kind, description in ((2, "C-BLDG NEW", "New (DWorq Offices)"),
                                          (9, "R-Single Family Dwelling", "SFR @ Sugar Creek Lot 159")):
            page, row = rows[index]
            rows[index] = (page, (row[0], kind, row[2], description, *row[4:6], "1", *row[7:]))
        rows[-2] = (2, ("TOTAL", "4", "", "", "", "", "4", "12,500", "", "$1,200.00"))
        rows[-1] = (2, ("GRAND TOTAL", "6", "", "", "", "", "4", "22,600", "", "$2,400.00"))
        report = LoganIssuedCollector.parse_cells(rows, REPORT_URL, PERIOD, "sha")
        office, _, _, home = report.records
        self.assertEqual(office.raw["logan_new_building_category"], "COMMERCIAL")
        self.assertEqual(home.raw["logan_new_building_category"], "SINGLE_FAMILY")
        self.assertEqual((home.raw["subdivision"], home.raw["lot_number"]), ("Sugar Creek", "159"))
        page, row = rows[9]
        rows[9] = (page, (*row[:3], "Remodel of SFR @ Sugar Creek Lot 159", *row[4:]))
        report = LoganIssuedCollector.parse_cells(rows, REPORT_URL, PERIOD, "sha")
        self.assertIsNone(report.records[-1].raw["logan_new_building_category"])

    def test_latest_closed_reports_only_expose_newer_verified_issuance(self):
        collector = LoganIssuedCollector()
        october = date(2026, 10, 1)
        oct_url = collector.landing_url.split("/government/")[0] + "/departments/comdev/building/October.pdf"
        index = Mock(text="", url=collector.landing_url)
        session = Mock()
        session.get.side_effect = [index, Mock(content=b"%PDF-oct", url=oct_url),
                                   Mock(content=b"%PDF-sept", url=REPORT_URL)]
        october_rows = [(page, tuple(cell.replace("SEPTEMBER", "OCTOBER").replace("09/", "10/") for cell in row))
                        for page, row in fixture_rows() if row[0] != "2026-00000014"]
        october_rows[-2] = (2, ("TOTAL", "7", "", "", "", "", "7", "10,500", "", "$1,100.00"))
        october_rows[-1] = (2, ("GRAND TOTAL", "9", "", "", "", "", "7", "20,600", "", "$2,300.00"))
        october_rows = [(page, (("2025" + row[0][4:], *row[1:]) if row[0].startswith("2026-") else row))
                        for page, row in october_rows]
        editions = [collector.parse_cells(october_rows, oct_url, october, "oct"),
                    collector.parse_cells(fixture_rows(), REPORT_URL, PERIOD, "sep")]
        with patch.object(collector, "report_links", return_value=[(october, oct_url), (PERIOD, REPORT_URL)]), \
                patch.object(collector, "parse_report", side_effect=editions):
            result = collector.collect(session, today=date(2026, 12, 6))
        self.assertEqual(result.coverage_metadata["report_periods"], ["2026-09", "2026-10"])
        self.assertIn("November 2026", result.coverage_metadata["coverage_scope_note"])
        self.assertTrue(result.coverage_metadata["coverage_is_partial"])
        self.assertEqual({p.raw["publication_scope"] for p in result.permits if p.issued_date.startswith("2026-09")},
                         {"historical"})
        self.assertEqual({p.raw["publication_scope"] for p in result.permits if p.issued_date.startswith("2026-10")},
                         {"current"})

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

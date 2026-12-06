from datetime import date
from decimal import Decimal
from unittest import TestCase
from unittest.mock import Mock, patch

from utah_permits.collectors.vineyard_issued import VineyardIssuedCollector


_TODAY = date(2026, 12, 6)
_URL = "https://www.vineyardutah.gov/example.pdf"
_HEADER = ["date", "Permit #", "Permit type", "description", "Builder", "subdivision", "Lot #",
           "street address", "Parcel\nNumber", "Valuation"]


class VineyardIssuedTests(TestCase):
    def test_selects_latest_city_link_and_excludes_foreign_file(self):
        html = """
        <a href="/october.pdf">Active Building Permits 10.2026</a>
        <a href="https://www.vineyardutah.gov/november.pdf?t=1">Active Building Permits 11.2026</a>
        <a href="https://example.test/file.pdf">Active Building Permits 12.2026</a>
        <a href="/january.pdf">Active Building Permits 01.2027</a>
        """
        self.assertEqual((date(2026, 11, 1), "https://www.vineyardutah.gov/november.pdf?t=1"),
                         VineyardIssuedCollector.report_link(html, _TODAY))

    def test_active_report_checks_count_and_keeps_distinct_shell_and_unit_ids(self):
        rows = [
            ["9/11/26", "26-149", "Townhome", "Townhome Shell", "Builder LLC", "Orchards", "1 and 2", "11-15 Example St", "", "0.00"],
            ["9/11/26", "26-149.1", "Townhome Unit", "Phase 4 - Unit 1 (Type H1)", "Builder LLC", "Orchards", "1",
             "11 Example St", "12:345:6789", "300,000.11"],
            ["4/18/26", "26-066", "Single-Family\nDwelling", "SFD; Finished basement", "Owner/Builder", "East Addition",
             "2", "22 Example St", "12:345:6790", "100,000.89"],
        ]
        with patch("utah_permits.collectors.vineyard_issued.pdfplumber.open", return_value=self.pdf(rows, "401,001.00", "3")):
            with self.assertRaisesRegex(ValueError, "valuation total"):
                VineyardIssuedCollector.parse_report(b"fixture", _URL, _TODAY)
        with patch("utah_permits.collectors.vineyard_issued.pdfplumber.open", return_value=self.pdf(rows, "400,001.00", "4")):
            with self.assertRaisesRegex(ValueError, "record count"):
                VineyardIssuedCollector.parse_report(b"fixture", _URL, _TODAY)
        with patch("utah_permits.collectors.vineyard_issued.pdfplumber.open", return_value=self.pdf(rows, "400,001.00", "3")):
            permits, total = VineyardIssuedCollector.parse_report(b"fixture", _URL, _TODAY)
        self.assertEqual(Decimal("400001.00"), total)
        shell, unit, home = permits
        self.assertIsNone(shell.raw["new_building_category"])
        self.assertEqual(["26-149.1"], shell.raw["related_child_permit_numbers"])
        self.assertEqual("UT:VINEYARD:26-149.1", unit.key)
        self.assertEqual("26-149", unit.raw["related_permit_number"])
        self.assertEqual(("4", "1", 1, "Builder (city report)"),
                         (unit.raw["phase"], unit.raw["lot"], unit.units, unit.raw["contractor_role"]))
        self.assertEqual(f"{_URL}#page=1", unit.agency_permit_url)
        self.assertIsNone(unit.construction_type)
        self.assertEqual("historical", home.raw["publication_scope"])
        self.assertIsNone(home.contractor)

    def test_qualifies_ground_up_only_and_does_not_allocate_project_units_to_phases(self):
        classify = VineyardIssuedCollector._new_build_kind
        self.assertEqual((None, None), classify("Residential New Construction", "Pool pump house"))
        self.assertEqual((None, None), classify("Commercial New Construction", "Promenade open space"))
        self.assertEqual((None, None), classify("Other", "Type I kitchen hood replacement"))
        self.assertEqual((None, None), classify("Multi-Family Dwelling", "Phase 3 of 380 unit multifamily project"))
        self.assertEqual(("MULTIFAMILY", None), classify("Multi-Family Dwelling", "Phase 1 of 380 unit multifamily project"))
        self.assertEqual(("MULTIFAMILY", 234), classify("Commercial New Construction", "Mixed Use building w/234 residential units"))

    def test_report_retains_issued_identity_without_inventing_a_missing_value_or_site(self):
        rows = [["11/20/26", "26-191", "Single-Family Dwelling", "SFD", "", "", "", "", "", ""]]
        with patch("utah_permits.collectors.vineyard_issued.pdfplumber.open", return_value=self.pdf(rows, "0.00", "1")):
            permits, total = VineyardIssuedCollector.parse_report(b"fixture", _URL, _TODAY)
        self.assertEqual(Decimal("0.00"), total)
        self.assertEqual("26-191", permits[0].permit_number)
        self.assertIsNone(permits[0].valuation)
        self.assertIsNone(permits[0].raw["new_building_category"])

    @staticmethod
    def pdf(rows, valuation, count):
        page = Mock(page_number=1)
        page.extract_text.return_value = f"Permit reports\nIssue Date\nrecords 1 to {count} of {count}"
        page.extract_tables.return_value = [[_HEADER, *rows, ["Subtotal:", *([None] * 8), valuation]]]
        pdf = Mock(pages=[page])
        wrapper = Mock()
        wrapper.__enter__ = Mock(return_value=pdf)
        wrapper.__exit__ = Mock(return_value=False)
        return wrapper

from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal
import unittest

from utah_permits.collectors.riverton_issued import MonthlyRegister, RegisterRow, RivertonIssuedCollector


class RivertonIssuedTests(unittest.TestCase):
    def test_index_chooses_three_contiguous_closed_months(self):
        html = "".join(
            f'<a href="/building/permit-reports/building-permit-report-{month}-2026.{kind}">Report</a>'
            for month in ("august", "september", "october", "november", "december") for kind in ("pdf", "xlsx")
        )
        reports = RivertonIssuedCollector.discover_reports(html, date(2026, 12, 5))
        self.assertEqual([9, 10, 11], [period.month for period, _ in reports])
        with self.assertRaisesRegex(ValueError, "missing a recent monthly"):
            RivertonIssuedCollector.discover_reports(html.replace("october-2026.pdf", "october-2026.jpeg"), date(2026, 12, 5))

    def test_companion_pdf_checks_totals_numbers_and_dates(self):
        period_label = "09/01/2026 - 09/30/2026"
        rows = RivertonIssuedCollector._parse_workbook([
            (None, None, "Permit Report"), (period_label,),
            ("Permit #", "Issue Date", "Project Description", None, "Site Address", "Primary Contractor", "Subdivision", "Status", "Valuation"),
            ("Group: Roofing-Permit",),
            (18001, datetime(2026, 9, 14), "Re-roof", None, "1 Test Drive", None, None, "Issued", 0),
            (18002, None, "Re-roof", None, "2 Test Drive", None, None, "Issued", 0),
            ("Group Total: 2",), ("Total Records: 2",),
        ], period_label)
        lines = list(enumerate([
            "Permit Report", period_label, "Group: Roofing-Permit", "18001 9/14/2026 Re-roof Issued 0",
            "13400 South", "18002 Re-roof Issued 0", "Group Total: 2", "Total Records: 2 10/1/2026",
        ], start=1))
        pages = {}
        RivertonIssuedCollector._check_pdf(rows, lines, period_label, pages)
        self.assertEqual(4, pages[("Roofing-Permit", "18001", date(2026, 9, 14))])
        with self.assertRaisesRegex(ValueError, "disagree"):
            RivertonIssuedCollector._check_pdf(rows, [
                (page, line.replace("9/14/2026", "9/15/2026")) for page, line in lines
            ], period_label, {})
        with self.assertRaisesRegex(ValueError, "mismatched group total"):
            RivertonIssuedCollector._check_pdf(rows, [
                (page, line.replace("Group Total: 2", "Group Total: 3")) for page, line in lines
            ], period_label, {})

    def test_november_id_requires_unique_exact_match_and_in_month_confirmation(self):
        november = RegisterRow("", date(2026, 11, 15), "Building-MFR Permit", "5-plex Townhome", "1 Test Drive",
                               "Example Construction", "", "Issued", Decimal("300000"), Decimal("5000"), "1234")
        october = replace(november, number="18001", square_feet=None, parcel="")
        rows = [self.report(10, [october]), self.report(11, [november, replace(november, address="2 Test Drive")])]
        permits, missing, outside, undated = RivertonIssuedCollector.reconcile(rows)
        self.assertEqual((1, 0, 0), (missing, outside, undated))
        permit, = permits
        self.assertEqual("UT:RIVERTON:18001", permit.key)
        self.assertEqual("2026-11-15", permit.issued_date)
        self.assertEqual("MULTIFAMILY", permit.raw["new_building_category"])
        self.assertEqual("Primary Contractor", permit.raw["contractor_role"])
        self.assertEqual("1234", permit.apn)
        self.assertEqual(5000.0, permit.raw["square_feet"])
        self.assertEqual("https://example.test/10.pdf#page=2", permit.source_url)
        self.assertEqual("https://example.test/11.pdf#page=2", permit.raw["square_footage_source_url"])
        self.assertEqual([], RivertonIssuedCollector.reconcile(rows[:1])[0])
        self.assertEqual([], RivertonIssuedCollector.reconcile([
            self.report(10, [october, replace(october, number="18002")]), self.report(11, [november]),
        ])[0])

    def test_groups_and_work_description_both_limit_new_building_classification(self):
        row = RegisterRow("18001", date(2026, 10, 15), "Building-SFR Permit", "SFR", "1 Test Drive", "", "", "Issued", None)
        self.assertEqual("SINGLE_FAMILY", row.new_building_category)
        self.assertIsNone(replace(row, description="SFR remodel").new_building_category)
        self.assertIsNone(replace(row, group="Detached Garage", description="new detached garage").new_building_category)
        self.assertIsNone(replace(row, group="Building- Commercial", description="New tenant buildout").new_building_category)
        self.assertEqual([], RivertonIssuedCollector.reconcile([self.report(10, [replace(row, status="Applied")])])[0])

    @staticmethod
    def report(month, rows):
        return MonthlyRegister(
            date(2026, month, 1), rows, f"https://example.test/{month}.pdf", f"https://example.test/{month}.xlsx",
            "pdf_hash", "xlsx_hash", {(row.group, row.number, row.issued): 2 for row in rows},
        )

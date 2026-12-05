from datetime import date
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from utah_permits.classify import classify_permit
from utah_permits.collectors.ogden import OgdenCollector
from utah_permits.collectors.planning_notices import PlanningNoticeCollector


class CoverageCollectorTests(unittest.TestCase):
    def test_ogden_requires_confirmed_issuance_and_keeps_page_evidence(self):
        page = """Permit No. BLDC000123-2026
Permit Type:Building Commercial
Work Classification:New Build
Permit Status:Issued
Issue Date: 10/15/2026       Expiration Date: 4/13/2027
Location Address         Parcel Number        Project
123 W River Rd, Ogden, UT 84404      10-222-0123
Contacts
Example General Builders LLC    General Contractor
Description: Warehouse      Valuation: $975000.00
Total Sq Feet: 7,500.00
"""
        pending = page.replace("000123", "000124").replace("Status:Issued", "Status:Pending Permit Signature")
        [permit] = OgdenCollector.parse_report(
            pending + "\f" + page, "https://example.test/October", date(2026, 10, 1), date(2026, 12, 5)
        )
        self.assertEqual(permit.permit_number, "BLDC000123-2026")
        self.assertEqual(permit.source_url, "https://example.test/October#page=2")
        self.assertEqual(permit.contractor, "Example General Builders LLC")
        self.assertEqual(permit.valuation, 975000)
        self.assertEqual(permit.raw["expiration_date"], "2027-04-13")
        self.assertTrue(classify_permit(permit).qualifies)

    def test_ogden_collects_recent_linked_editions_and_reports_gaps(self):
        collector = OgdenCollector()
        html = """
        <a href="/DocumentCenter/View/41119/AUGUST-2026">Aug</a>
        <a href="/DocumentCenter/View/41407/SEPTEMBER-2026">Sep</a>
        <a href="/DocumentCenter/View/41919/OCTOBER-2026">Oct</a>
        <span>Nov</span><span>Dec</span>
        """
        session = Mock()
        session.get.return_value = SimpleNamespace(
            text=html, url=collector.landing_url, raise_for_status=lambda: None,
        )
        edition = (
            "Permit No. BLDC000{number}-2026\nPermit Type:Building Commercial\n"
            "Work Classification:New Build\nPermit Status:Issued\nIssue Date: {month}/15/2026\n"
        )
        september = edition.format(number=101, month=9)
        october = edition.format(number=102, month=10)
        collector._read_report = Mock(side_effect=[(september, "a" * 64), (october, "b" * 64)])
        result = collector.collect(session, today=date(2026, 12, 5))
        self.assertEqual([permit.issued_date for permit in result.permits], ["2026-09-15", "2026-10-15"])
        self.assertIn("Months without a linked edition: November 2026, December 2026.", result.note)
        self.assertIn("September 2026: 1 PDF pages, 1 readable permit forms, 1 unique issued permits", result.note)
        self.assertIsNone(result.issuance_error)
        self.assertEqual(result.permits[0].raw["source_file_sha256"], "a" * 64)

    def test_ogden_counts_media_and_refuses_ambiguous_form_copies(self):
        sheet = "Permit No. BLDC000123-2026\nPermit Status:Issued\nIssue Date: 10/15/2026"
        conflict = sheet.replace("10/15/2026", "10/16/2026")
        pending = sheet.replace("Issued", "Fees Due").replace("10/15/2026", "").replace("000123", "000124")
        text = "\f".join([sheet, sheet, conflict, pending, "Terms on a continuation page", "", ""])
        accepted, counts = OgdenCollector.reconcile_report(
            text, "https://example.test/october", date(2026, 10, 1), date(2026, 12, 5)
        )
        self.assertEqual(accepted, [])
        self.assertEqual(counts, {"pages": 6, "forms": 4, "duplicates": 2, "nonissued": 1,
                                  "continuations": 1, "image_only": 1, "review": 1})

    def test_planning_requires_a_project_location_and_keeps_approximate_site_separate(self):
        html = """<dl><dt>Event Start Date & Time</dt><dd>December 8, 2026 at 6:00 PM</dd>
        <dd class="agenda">The Planning Commission will meet at 20 North Main Street.

        1. Planned development amendment for a new building, generally located west of Pioneer Road and north of East Parkway. Case No. 2026-PDA-027.

        2. Consider a zone text amendment.
        </dd></dl>"""
        collector = PlanningNoticeCollector("St. George", 242)
        [project] = collector.parse_notice(html, "https://example.test/agenda")
        self.assertEqual(project.permit_number, "PLAN-2026-PDA-027")
        self.assertEqual(project.address, "")
        self.assertEqual(project.raw["approximate_location"], "west of Pioneer Road and north of East Parkway")
        self.assertFalse(project.has_issue_date)
        self.assertFalse(classify_permit(project).qualifies)

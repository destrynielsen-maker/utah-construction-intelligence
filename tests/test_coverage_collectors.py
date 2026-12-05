from datetime import date
import unittest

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
        self.assertTrue(classify_permit(permit).qualifies)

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

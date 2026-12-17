"""Scope and failure controls for the Salt Lake City Planning Commission."""
import unittest
from dataclasses import replace
from unittest.mock import Mock

from utah_permits.collectors.salt_lake_city import SaltLakeCityCollector as City
from utah_permits.permit_events import permit_lifecycle


INDEX = """
<dt>Public Body Name</dt><dd>Planning Commission</dd><dt>Entity Name</dt><dd>Salt Lake City</dd>
<table>
<tr><td><a href="/pmn/sitemap/notice/3.html">SLC Planning Commission Agenda</a></td><td>2026/12/09 05:30 PM</td></tr>
<tr><td><a href="/pmn/sitemap/notice/2.html">SLC Planning Commission Agenda</a></td><td>2026/11/18 05:30 PM</td></tr>
<tr><td><a href="/pmn/sitemap/notice/1.html">SLC Planning Commission Amended Agenda</a></td><td>2026/10/28 05:30 PM</td></tr>
</table>"""
DAY = "2026-11-18"
URL = "https://www.utah.gov/pmn/sitemap/notice/1120971.html"
AGENDA = """PLANNING COMMISSION AGENDA
Wednesday, November 18, 2026 at 5:30 PM
MEETING OPENING
1. Approval of the Minutes
2. Design Review for The Hank at Approximately 670 S West Temple - Jarod Hall, representing the property owner, is requesting approval to develop a 21-unit condominium building. The current 12-unit building is on this property. (Staff Contact: Test) Petition Number: PLNPCM2026-00649
3. Zoning Map and General Plan Amendment at Approximately 1556 S 500 E - The applicant requests a change.
A. Zoning Map Amendment. Petition Number: PLNPCM2026-00682
B. General Plan Amendment. Petition Number: PLNPCM2026-00730
4. Planned Development Text Amendment - Citywide code update. Petition Number: PLNPCM2026-00611
"""


class CommissionTests(unittest.TestCase):
    def test_scope_and_calendar(self):
        hank, rezone = City.parse_agenda(AGENDA, DAY, URL)
        self.assertEqual(hank.units, 21)
        self.assertEqual(hank.raw["reported_party_role"], "Owner representative")
        self.assertIsNone(hank.contractor)
        self.assertNotIn("Staff Contact", hank.raw["description"])
        self.assertEqual(permit_lifecycle(hank)["record_kind"], "planning")
        self.assertIsNone(permit_lifecycle(hank)["issue_date"])
        self.assertEqual(rezone.raw["petition_numbers"], ["PLNPCM2026-00682", "PLNPCM2026-00730"])
        self.assertEqual(City._editions(INDEX)[1][0], DAY)
        for altered in (INDEX.replace("Salt Lake City", "South Salt Lake"),
                        INDEX.replace("2026/10/28", "2026/11/18"), INDEX.replace("Amended Agenda", "Canceled Agenda")):
            with self.assertRaises(ValueError):
                City._editions(altered)
        for altered in (AGENDA.replace("November 18", "November 17"), AGENDA.replace("3. Zoning", "5. Zoning"),
                        AGENDA.replace("PLNPCM2026-00649", "unknown")):
            with self.assertRaises(ValueError):
                City.parse_agenda(altered, DAY, URL)

    def test_primary_alias_duplicate_and_revision(self):
        hank, rezone = City.parse_agenda(AGENDA, DAY, URL)
        self.assertEqual(len(City.bind_petitions([hank, hank], {})), 1)
        old = replace(rezone, permit_number="SLC-PLAN-PLNPCM2026-00730")
        bound, = City.bind_petitions([rezone], {old.key: old})
        self.assertEqual(bound.key, old.key)
        revised = City.parse_agenda(AGENDA.replace("21-unit", "22-unit"), DAY, URL)[0]
        changed, = City.bind_petitions([revised], {hank.key: hank})
        repeat, = City.bind_petitions([revised], {changed.key: changed})
        self.assertEqual(len(repeat.raw["commission_agendas"]), 2)
        self.assertEqual(repeat.units, 22)
        with self.assertRaises(ValueError):
            City.bind_petitions([hank, revised], {})
        with self.assertRaises(ValueError):
            City.bind_petitions([rezone], {old.key: old, rezone.key: rezone})
        with self.assertRaises(ValueError):
            City.bind_petitions([replace(hank, address="600 S West Temple")], {hank.key: hank})

    def test_failed_notice_discards_window_and_stops(self):
        session = Mock()
        index = Mock(text=INDEX, status_code=200, url=City.landing_url)
        denied = Mock(status_code=403)
        denied.raise_for_status.side_effect = RuntimeError("denied")
        session.get.side_effect = [index, denied]
        with self.assertRaisesRegex(RuntimeError, "denied"):
            City().collect(session)
        self.assertEqual(session.get.call_count, 2)
        for call in session.get.call_args_list:
            self.assertTrue(call.args[0].startswith("https://www.utah.gov/pmn/"))
            self.assertFalse(call.kwargs["allow_redirects"])

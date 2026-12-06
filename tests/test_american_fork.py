from __future__ import annotations

import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from xml.etree import ElementTree

import requests

from utah_permits import pipeline
from utah_permits.classify import classify_permit
from utah_permits.collectors.american_fork import AmericanForkCollector, AmericanForkNoticesCollector
from utah_permits.storage import load_permits


class AmericanForkTests(unittest.TestCase):
    def test_active_project_rows_keep_only_live_project_stages(self) -> None:
        rows = [
            ["Project", "Location", "Permit Type", "Status", "Date"],
            [
                "High Pointe Apartments",
                "695 East 620 South",
                "Commercial\nApartments &\nTownhomes",
                "Application under\nreview",
                "6-23-26",
            ],
            [
                "Sunline Landscapes",
                "360 East 1700 South",
                "New Commercial",
                "Under\nConstruction",
                "5-28-26",
            ],
            [
                "Edgewater Townhomes",
                "491-509 South 1110 West Lots 319-324",
                "Multifamily",
                "Under Construction",
                "4-28-26",
            ],
            [
                "IBC",
                "856 East 930 South",
                "Commercial Remodel",
                "Under Construction",
                "2-23-26",
            ],
            [
                "Autumn Crest",
                "1045 North 950 East Lot 58",
                "New Residential",
                "Completed",
                "2-25-26",
            ],
        ]

        permits = AmericanForkCollector.parse_report_rows(rows, "https://example.test/report.pdf")
        self.assertEqual(4, len(permits))
        self.assertEqual("PERMIT_REVIEW", permits[0].raw["lead_stage"])
        self.assertEqual("2026-06-23", permits[0].issued_date)

        by_project = {p.project_name: p for p in permits}
        classify_permit(by_project["High Pointe Apartments"])
        classify_permit(by_project["Sunline Landscapes"])
        classify_permit(by_project["Edgewater Townhomes"])
        classify_permit(by_project["IBC"])

        self.assertFalse(by_project["High Pointe Apartments"].qualifies)
        self.assertEqual("COMMERCIAL", by_project["Sunline Landscapes"].classification)
        self.assertTrue(by_project["Sunline Landscapes"].qualifies)
        self.assertEqual("MULTIFAMILY", by_project["Edgewater Townhomes"].classification)
        self.assertTrue(by_project["Edgewater Townhomes"].qualifies)
        self.assertFalse(by_project["IBC"].qualifies)

    def test_expiration_is_kept_separate_from_the_reported_construction_status(self) -> None:
        row = ["Listed building", "100 E Main St", "Commercial New", "Under Construction", "Permit Expired 6-14-26"]
        permit, = AmericanForkCollector.parse_report_rows([row], "https://example.test/report.pdf")
        self.assertEqual(permit.raw["date_semantics"], "reported_permit_expiration_date")
        self.assertEqual(permit.raw["report_status"], "Under Construction")
        self.assertIn("expired on 2026-06-14", permit.raw["description"])
        self.assertFalse(permit.has_issue_date)

    def test_public_notices_keep_development_hearings_only(self) -> None:
        html = """
        <html><body>
        <p><span>09.14.2026</span><span>Public Hearing - North Pointe Business Park, Building C - Amended Final Plat</span></p>
        <p><span>08.19.2026</span><span>Public Hearing - Chipman and Stake Center 2 Annexation</span></p>
        <p><span>09.016.2026</span><span>Public Hearing - Westfields Rezone</span></p>
        <p><span>09.02.2026</span><span>Public Hearing - Chapter 12.16 Park Strips and Trees - Code Text Amendment</span></p>
        </body></html>
        """
        permits = AmericanForkNoticesCollector.parse_notices_html(html, "https://example.test/notices")

        self.assertEqual(3, len(permits))
        self.assertEqual("2026-09-16", permits[0].issued_date)
        self.assertEqual("Westfields Rezone", permits[0].project_name)
        self.assertEqual("2026-09-14", permits[1].issued_date)
        self.assertEqual("PLANNING", permits[1].raw["lead_stage"])
        for permit in permits:
            classify_permit(permit)
            self.assertFalse(permit.qualifies)
            self.assertEqual(0, permit.score)

    def test_discover_city_report_and_reject_unofficial_links(self):
        label = "American Fork City Community Development Active and Pending Projects"
        listing = f'<a href="/DocumentCenter/View/18201/Active-and-Pending-Projects">{label}</a>'
        self.assertEqual(AmericanForkCollector.discover_report(listing, AmericanForkCollector.landing_url),
                         "https://www.americanfork.gov/DocumentCenter/View/18201/Active-and-Pending-Projects")
        off_site = listing.replace("/DocumentCenter", "https://other.example/DocumentCenter")
        with self.assertRaisesRegex(RuntimeError, "one official report"):
            AmericanForkCollector.discover_report(off_site, AmericanForkCollector.landing_url)

    def test_failed_inventory_retains_records_while_state_planning_is_fresh(self):
        inventory, notices = AmericanForkCollector(), AmericanForkNoticesCollector()
        activity = ["Sunline Landscapes", "360 East 1700 South", "New Commercial", "Under Construction", "6-30-26"]
        prior_inventory, = inventory.parse_report_rows([activity], inventory.report_url)
        label = "American Fork City Community Development Active and Pending Projects"
        listing = f'<a href="{inventory.report_url}">{label}</a>'
        state_url = "https://www.utah.gov/pmn/sitemap/notice/1124635.html"
        state_index = ('<table><tr><td><a href="/pmn/sitemap/notice/1124635.html">'
                       'Planning Commission December 2 Public Notice</a></td></tr></table>')
        state_notice = (
            '<dl><dt>Event Start Date &amp; Time</dt><dd>December 2, 2026 6:00 PM</dd>'
            '<dd class="agenda">American Fork City Planning Commission\n'
            'A proposed Zone Change, known as Payne Properties, located at approximately 20 S Jencks Ave, '
            'American Fork City.</dd></dl>'
        )

        def response(url, status, body="", **headers):
            result = requests.Response()
            result.url = url
            result.status_code = status
            result._content = body.encode()
            result.headers.update(headers)
            return result

        session = Mock()
        pages = {
            inventory.landing_url: response(inventory.landing_url, 200, listing),
            inventory.report_url: response(inventory.report_url, 200, "%PDF",
                                           **{"Content-Disposition": "inline; filename=Projects-July%202026_20260706.pdf"}),
            notices.notices_url: response(notices.notices_url, 404),
            notices.public_body_url: response(notices.public_body_url, 200, state_index),
            state_url: response(state_url, 200, state_notice),
        }
        session.get.side_effect = lambda url, timeout: pages[url]
        with (
            TemporaryDirectory() as directory,
            patch.object(pipeline, "COLLECTORS", [inventory, notices]),
            patch.object(pipeline, "datetime", wraps=datetime) as clock,
            patch("utah_permits.collectors.american_fork.new_session", return_value=session),
            patch.object(inventory, "parse_report_pdf", return_value=[prior_inventory]),
        ):
            root = Path(directory)
            store = root / "data" / "permits.json"
            clock.now.return_value = datetime(2026, 12, 4, 18, tzinfo=timezone.utc)
            first_inventory, first_notices = pipeline.run(root)["sources"]
            self.assertEqual(first_inventory["status"], "stale")
            self.assertEqual(first_inventory["report_periods"][0]["edition"], "July 2026")
            self.assertEqual(first_notices["technical_status"], "ok")
            self.assertIn("City notices page unavailable", first_notices["note"])
            original = load_permits(store)[prior_inventory.key]
            self.assertEqual(original.raw["source_edition"], "July 2026")

            pages[inventory.report_url] = response(inventory.report_url, 404)
            clock.now.return_value = datetime(2026, 12, 6, 18, tzinfo=timezone.utc)
            failed_inventory, fresh_notices = pipeline.run(root)["sources"]
            self.assertEqual((failed_inventory["status"], failed_inventory["technical_status"]), ("degraded", "error"))
            self.assertEqual(failed_inventory["freshness_status"], "stale")
            self.assertEqual(failed_inventory["last_success_at"], first_inventory["last_success_at"])
            self.assertEqual(failed_inventory["latest_construction_date"], "2026-06-30")
            self.assertTrue(failed_inventory["cached_data_available"])
            self.assertEqual(fresh_notices["latest_project_date"], "2026-12-02")
            permits = load_permits(store)
            self.assertEqual(permits[original.key], original)
            self.assertIn("UT:AMERICAN FORK:AF-HEAR-62571D780D83", permits)
            self.assertTrue(all(not permit.has_issue_date for permit in permits.values()))
            rss = ElementTree.parse(root / "public" / "feeds" / "new-construction.xml")
            self.assertEqual(rss.findall("./channel/item"), [])


if __name__ == "__main__":
    unittest.main()

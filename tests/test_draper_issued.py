from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
from xml.etree import ElementTree

from utah_permits import pipeline
from utah_permits.classify import classify_permit
from utah_permits.collectors.draper_issued import HEADERS, DraperIssuedCollector
from utah_permits.storage import load_permits


TODAY = date(2026, 12, 5)
SFD = (
    "BLD-1417-2026", "Building", "New Building", "Issuance", "12/04/2026", "674998",
    "207 Bainbridge Phase 2 - SFD", "1031 E 12555 S", "2800000001", "Bainbridge Phase 2", "LOT 207",
)


def html_report(*rows):
    return "<table><tr>" + "".join(f"<th>{label}</th>" for label in HEADERS) + "</tr>" + "".join(
        "<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows
    ) + "</table>"


class DraperIssuedTests(TestCase):
    def test_report_validation_and_held_permits(self):
        stale = ("BLD-1433-2026", *SFD[1:4], "09/15/2026", *SFD[5:])
        ambiguous = ("BLD-1422-2026", *SFD[1:7], "200 Example Dr", *SFD[8:])
        conflicting = (*ambiguous[:7], "201 Example Dr", *ambiguous[8:])
        unissued = ("BLD-1477-2026", *SFD[1:3], "Application Review", *SFD[4:])
        nonbuilding = ("ELEC-1420-2026", "Trade", "Electrical", *SFD[3:])
        source_rows = DraperIssuedCollector.report_rows(html_report(SFD, SFD, stale, ambiguous, conflicting, unissued, nonbuilding))
        permits, duplicates, held = DraperIssuedCollector.parse_rows(source_rows, TODAY)
        permit, = permits
        self.assertEqual((duplicates, set(held)), (1, {stale[0], ambiguous[0], unissued[0]}))
        self.assertEqual((permit.key, permit.issued_date, permit.status), ("UT:DRAPER:BLD-1417-2026", "2026-12-04", "Issuance"))
        self.assertEqual((permit.valuation, permit.address), (674998, "1031 E 12555 S"))
        self.assertEqual((permit.raw["subdivision"], permit.raw["lot_number"], permit.raw["phase"]),
                         ("Bainbridge Phase 2", "LOT 207", "Phase 2"))
        self.assertTrue(permit.has_issue_date)
        self.assertIsNone(permit.contractor)
        self.assertEqual(permit.source_url, DraperIssuedCollector.landing_url + "#:~:text=BLD-1417-2026")
        self.assertEqual(classify_permit(permit).classification, "SINGLE_FAMILY")
        with self.assertRaisesRegex(RuntimeError, "column headings"):
            DraperIssuedCollector.report_rows("<p>Sign in</p>")

    def test_conservative_new_building_classification(self):
        category = DraperIssuedCollector.building_category
        self.assertEqual(category("New Building", "Showroom, offices and leasable spaces."), "COMMERCIAL")
        self.assertEqual(category("New Building", "New fourplex"), "MULTIFAMILY")
        self.assertIsNone(category("New Building", "Single-family remodel"))
        self.assertIsNone(category("New Accessory Building", "Single-family dwelling ADU"))
        self.assertIsNone(category("New Building", "Possible retail besides apartments"))

    def test_collection_exports_and_repeat_rss_identity(self):
        issued = DraperIssuedCollector()
        body = html_report(SFD)
        response = Mock(url=issued.landing_url, content=body.encode(), text=body)
        session = Mock()
        session.get.return_value = response
        actual_collect = issued.collect
        with (
            TemporaryDirectory() as directory,
            patch.object(pipeline, "COLLECTORS", [issued]),
            patch.object(pipeline, "datetime", wraps=datetime) as clock,
            patch.object(issued, "collect", side_effect=lambda: actual_collect(session, today=TODAY)),
        ):
            root = Path(directory)
            clock.now.return_value = datetime(2026, 12, 5, 20, tzinfo=timezone.utc)
            first = pipeline.run(root)
            expected_key = "UT:DRAPER:BLD-1417-2026"
            self.assertEqual(first["sources"][0]["records_accepted"], 1)
            self.assertEqual(first["sources"][0]["current_issued_leads"], 1)
            rss_path = root / "public" / "feeds" / "new-construction.xml"
            item, = ElementTree.parse(rss_path).findall("./channel/item")
            self.assertIn(expected_key, item.findtext("guid"))
            self.assertIn("permit", item.findtext("link"))

            clock.now.return_value = datetime(2026, 12, 6, 20, tzinfo=timezone.utc)
            second = pipeline.run(root)
            repeated, = ElementTree.parse(rss_path).findall("./channel/item")
            self.assertEqual((item.findtext("guid"), item.findtext("pubDate")),
                             (repeated.findtext("guid"), repeated.findtext("pubDate")))
            self.assertEqual(second["total_stored"], 1)
            self.assertEqual(set(load_permits(root / "data" / "permits.json")), {expected_key})

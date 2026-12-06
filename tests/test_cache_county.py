from datetime import date
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from utah_permits.classify import classify_permit
from utah_permits.collectors.cache_county import CacheCountyCollector


def report(month: str, day: str, *rows: tuple[str, ...]) -> str:
    # Mirror the county's published markup, including the TH/TD mismatch.
    archive = "".join(f'<option value="2026-{month}"></option>' for month in (9, 10, 11, 12))
    labels = "<tr><th>Permit</td><th>Permit Holder</td><th>Address</td><th>Parcel</td><th>Structure</td></tr>"
    body = "".join("<tr>" + "".join(f"<td>{field}</td>" for field in row) + "</tr>" for row in rows)
    return f'<select id="yearSelect">{archive}</select><h2>{month} 2026 Building Permits</h2>' \
        f"<br>Issue Date: <b>{day}</b><table>{labels}{body}</table>"


class CacheCountyTests(TestCase):
    def test_dated_rows_keep_the_county_as_issuer_and_permit_holder_role(self):
        html = report(
            "November", "November 5, 2026",
            ("15993", "Example Construction", "290 W 550 N  , Smithfield", "08-240-0018", "Single Dwelling"),
            ("15994", "Holder", "200 W 50 N, County-Richmond", "09-057-0006", "Commercial"),
        )
        records, count = CacheCountyCollector.parse_report(
            html, "https://example.test/register", date(2026, 11, 1), date(2026, 12, 5)
        )
        home, commercial = map(classify_permit, records)
        self.assertEqual(count, 2)
        self.assertEqual(home.key, "UT:CACHE COUNTY:15993")
        self.assertEqual(home.issued_date, "2026-11-05")
        self.assertEqual(home.address, "290 W 550 N, Smithfield")
        self.assertEqual(home.raw["permitting_service_area"], "Smithfield")
        self.assertTrue(home.qualifies)
        self.assertEqual(home.raw["reported_party_role"], "Permit holder (county register)")
        self.assertIsNone(home.contractor)
        self.assertIsNone(home.valuation)
        self.assertEqual(commercial.raw["permitting_service_area"], "Unincorporated Cache County")
        self.assertFalse(commercial.qualifies)

    def test_archive_requires_a_confirmed_month_and_each_date(self):
        row = ("15993", "Holder", "290 W 550 N, Smithfield", "08-240-0018", "Single Dwelling")
        examples = [
            report("October", "November 5, 2026", row),
            report("November", "November 5, 2026", row).replace("Issue Date:", "Application Date:"),
            report("November", "December 5, 2026", row),
        ]
        for html in examples:
            with self.subTest(html=html), self.assertRaises(RuntimeError):
                CacheCountyCollector.parse_report(
                    html, "https://example.test/register", date(2026, 11, 1), date(2026, 12, 5)
                )

    def test_recent_archive_requests_and_counts(self):
        collector = CacheCountyCollector()
        records = [
            ("September", "September 1, 2026", "15769"), ("October", "October 2, 2026", "15838"),
            ("November", "November 5, 2026", "15993"), ("December", "December 1, 2026", "16038"),
        ]
        documents = {}
        for month, day, number in records:
            documents[month] = report(month, day, (number, "Holder", "290 W 550 N, Smithfield",
                                                  "08-240-0018", "Single Dwelling"))
        session = Mock()
        session.get.side_effect = [
            SimpleNamespace(text=documents[month], raise_for_status=lambda: None)
            for month in ("December", "September", "October", "November")
        ]
        result = collector.collect(session, today=date(2026, 12, 5))
        self.assertEqual([permit.permit_number for permit in result.permits], [row[-1] for row in records])
        self.assertEqual(result.coverage_metadata["raw_source_rows"], 4)
        self.assertEqual(result.coverage_metadata["requested_coverage_start"], "2026-09-01")
        self.assertEqual(result.coverage_metadata["requested_coverage_end"], "2026-12-05")
        self.assertEqual(result.permits[0].issued_date, "2026-09-01")
        self.assertEqual(result.permits[-1].issued_date, "2026-12-01")
        self.assertTrue(result.coverage_metadata["coverage_is_partial"])
        self.assertEqual([call.args[0].rsplit("=", 1)[-1] for call in session.get.call_args_list[1:]],
                         ["2026-9", "2026-10", "2026-11"])

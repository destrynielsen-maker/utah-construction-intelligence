from __future__ import annotations

from datetime import date, datetime, timezone
import unittest
from unittest.mock import Mock

from utah_permits.classify import classify_permit
from utah_permits.collectors.saratoga_springs_building import SaratogaSpringsBuildingCollector


def source_row(**fields):
    return {
        "ESRI_OID": 50, "CA_OB_ID_INT": 43111, "CASE_NUMBER": "BD-26-1986",
        "CASE_TYPE": "MFR-BLDNG", "CASE_TYPE_DESC": "Multi Family Residential- BUILDING",
        "CASE_NAME": "Bld 4 (4535-4542), Wildflower, Plat W-1", "CASE_STATUS": "ISSUED",
        "STATUS_CODE": "ISSUE", "DATE_PERMIT_ISSUE": "12/04/2026",
        "DATE_ISSUED": int(datetime(2026, 12, 4, 12, tzinfo=timezone.utc).timestamp() * 1000),
        "LOCATION": "1985,1981 W WILD BLOSSOM BLVD", "ADDRESS": None, "FULLADDR": None,
        "UNITSPRESENT": None, **fields,
    }


class SaratogaSpringsBuildingTests(unittest.TestCase):
    def setUp(self):
        self.collector = SaratogaSpringsBuildingCollector()
        self.start = date(2026, 12, 1)
        self.today = date(2026, 12, 5)

    def test_join_rows_preserve_children_without_inflating_permits_or_units(self):
        rows = [
            source_row(),
            source_row(ESRI_OID=51, FULLADDR="1985 W WILD BLOSSOM BLVD", UNITSPRESENT=1),
            source_row(ESRI_OID=52, FULLADDR="1981 W WILD BLOSSOM BLVD", UNITSPRESENT=1),
        ]
        permits, rejected = self.collector._parse_rows(rows, self.start, self.today)
        self.assertEqual(rejected, {})
        self.assertEqual(len(permits), 1)
        permit = permits[0]
        self.assertEqual(permit.key, "UT:SARATOGA SPRINGS:BD-26-1986")
        self.assertEqual(permit.issued_date, "2026-12-04")
        self.assertEqual(permit.status, "ISSUED")
        self.assertEqual(permit.raw["new_build_classification"], "MULTIFAMILY")
        self.assertTrue(classify_permit(permit).qualifies)
        self.assertIn("BD-26-1986", permit.source_url)
        self.assertIsNone(permit.units)
        self.assertEqual(permit.raw["linked_unit_addresses"], [
            {"address": "1981 W WILD BLOSSOM BLVD", "reported_units": 1},
            {"address": "1985 W WILD BLOSSOM BLVD", "reported_units": 1},
        ])

    def test_verified_terminal_state_retains_issue_date_and_other_work_keeps_its_type(self):
        rows = [
            source_row(CASE_STATUS="CANCELLED", STATUS_CODE="CLOSED"),
            source_row(CASE_NUMBER="BD-26-1991", CASE_TYPE="COM-RETAIL",
                       CASE_TYPE_DESC="Commercial_Retail Services- BUILDING", CASE_NAME="Tenant Finish"),
            source_row(CASE_NUMBER="BD-26-1992", CASE_TYPE="SFR-BLDNG",
                       CASE_TYPE_DESC="Single Family Residential- BUILDING", CASE_NAME="Residence addition"),
        ]
        permits, rejected = self.collector._parse_rows(rows, self.start, self.today)
        self.assertEqual(rejected, {})
        self.assertEqual(len(permits), 3)
        self.assertTrue(permits[0].is_inactive)
        self.assertEqual(permits[0].issued_date, "2026-12-04")
        self.assertIsNone(permits[1].raw["new_build_classification"])
        self.assertIsNone(permits[2].raw["new_build_classification"])
        self.assertFalse(classify_permit(permits[1]).qualifies)
        self.assertFalse(classify_permit(permits[2]).qualifies)

    def test_conflicting_identity_and_unverified_issue_dates_are_quarantined(self):
        rows = [
            source_row(),
            source_row(ESRI_OID=51, LOCATION="Different location"),
            source_row(CASE_NUMBER="BD-26-1991", DATE_PERMIT_ISSUE=""),
            source_row(CASE_NUMBER="BD-26-1992", DATE_PERMIT_ISSUE="12/03/2026"),
            source_row(CASE_NUMBER="BD-26-1993", CASE_STATUS="PENDING", STATUS_CODE="APP"),
        ]
        permits, rejected = self.collector._parse_rows(rows, self.start, self.today)
        self.assertEqual(permits, [])
        self.assertEqual(set(rejected), {"BD-26-1986", "BD-26-1991", "BD-26-1992", "BD-26-1993"})

    def test_reconciled_month_with_query_relative_ids(self):
        query = Mock(side_effect=[
            {"count": 2},
            {"objectIdFieldName": "ESRI_OID", "objectIds": [1, 2]},
            {"features": [{"attributes": source_row()}, {"attributes": source_row(ESRI_OID=51)}]},
        ])
        self.collector._query = query
        result = self.collector._read_period(Mock(), self.start, date(2027, 1, 1))
        self.assertEqual(len(result), 2)
        for call in query.call_args_list:
            self.assertEqual(
                call.kwargs["where"], "DATE_ISSUED >= date '2026-12-01' AND DATE_ISSUED < date '2027-01-01'",
            )

    def test_partial_monthly_response_cannot_produce_a_verified_collection(self):
        self.collector._query = Mock(side_effect=[
            {"count": 2},
            {"objectIdFieldName": "ESRI_OID", "objectIds": [1, 2]},
            {"features": [{"attributes": source_row()}], "exceededTransferLimit": True},
        ])
        with self.assertRaisesRegex(RuntimeError, "Incomplete Saratoga Springs permit page"):
            self.collector._read_period(Mock(), self.start, date(2027, 1, 1))

    def test_month_windows_account_for_the_requested_period(self):
        self.collector._read_period = Mock(return_value=[])
        result = self.collector.collect(session=Mock(), today=self.today)
        self.assertEqual(result.query_start, "2026-09-06")
        self.assertEqual(result.query_end, "2026-12-05")
        self.assertEqual([(r["query_start"], r["query_end"]) for r in result.period_reports], [
            ("2026-09-06", "2026-09-30"),
            ("2026-10-01", "2026-10-31"),
            ("2026-11-01", "2026-11-30"),
            ("2026-12-01", "2026-12-05"),
        ])

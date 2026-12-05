from datetime import UTC, date, datetime
from urllib.parse import parse_qs, urlsplit
import unittest
from unittest.mock import Mock, patch

from utah_permits.collectors.msd_cityworks import MSDCityworksCollector


_AS_OF = date(2026, 12, 5)


def _milliseconds(day, hour=16):
    return int(datetime(2026, 11, day, hour, tzinfo=UTC).timestamp() * 1000)


def _feature(number, oid, **fields):
    return {"attributes": {
        "objectid": oid, "case_number": number, "date_issued": _milliseconds(24, 1),
        "case_group": "Building", "date_accepted": _milliseconds(12), "date_closed": None,
        "case_type_desc": "Residential Single Family", "case_status": "ISSUEDWCOM", "status_code": "ISSUE",
        "city": "KEARNS", "location": "123 Sample Road, Kearns, 84118", **fields,
    }}


class MSDCityworksTests(unittest.TestCase):
    @staticmethod
    def collect(*payloads):
        session = Mock()
        session.get.side_effect = [Mock(**{"json.return_value": payload}) for payload in payloads]
        with patch.object(MSDCityworksCollector, "PAGE_SIZE", 2):
            result = MSDCityworksCollector().collect(session, as_of=_AS_OF)
        return result, session

    def test_bounded_pages_and_official_identity_preserve_city_date_and_original_codes(self):
        result, session = self.collect(
            {"count": 3}, {"features": [_feature("SFD26-001", 1), _feature("NCC26-003", 2,
             case_type_desc="Commercial New Construction", case_status="CLOSED", status_code="DONE",
             date_closed=_milliseconds(26))], "exceededTransferLimit": True},
            {"features": [_feature("TWN26-003", 3, case_status="2NDISS", status_code="OPEN")]},
        )
        self.assertEqual(2, len(result.permits))
        self.assertEqual([None, 0, 2], [call.kwargs["params"].get("resultOffset") for call in session.get.call_args_list])
        for call in session.get.call_args_list:
            self.assertIn("case_group = 'Building'", call.kwargs["params"]["where"])
            self.assertIn("2026-09-06", call.kwargs["params"]["where"])
            self.assertEqual("false", call.kwargs["params"]["returnGeometry"])
        p, closed = result.permits
        self.assertEqual("UT:GREATER SALT LAKE MUNICIPAL SERVICES DISTRICT:SFD26-001", p.key)
        self.assertEqual(("Kearns", "2026-11-23", "Issued"), (p.area, p.issued_date, p.status))
        self.assertEqual("ISSUEDWCOM", p.raw["cityworks_case_status"])
        self.assertEqual("2026-11-12", p.raw["application_recorded_date"])
        self.assertEqual("SINGLE_FAMILY", p.raw["new_building_category"])
        self.assertIsNone(p.contractor)
        self.assertEqual(["case_number = 'SFD26-001'"], parse_qs(urlsplit(p.source_url).query)["where"])
        self.assertEqual("2026-11-26", closed.raw["closure_date"])
        self.assertTrue(closed.is_inactive)
        self.assertFalse(closed.is_completed)

    def test_changed_count_and_duplicate_id_fail_instead_of_returning_a_partial_snapshot(self):
        with self.assertRaisesRegex(ValueError, "page size disagrees"):
            self.collect({"count": 2}, {"features": [_feature("SFD26-001", 1)]})
        with self.assertRaisesRegex(ValueError, "repeated or unordered"):
            self.collect({"count": 2}, {"features": [_feature("SFD26-001", 1), _feature("SFD26-001", 2)]})

    def test_building_scope_holds_unrecognized_city_and_keeps_trades_unqualified(self):
        result, _ = self.collect({"count": 2}, {"features": [
            _feature("SFD26-001", 1, city="SALT LAKE CITY"),
            _feature("EMP26-002", 2, case_type_desc="Residential Elec/Mech/Plumb Permit"),
        ]})
        permit, = result.permits
        self.assertEqual("EMP26-002", permit.permit_number)
        self.assertIsNone(permit.raw["new_building_category"])

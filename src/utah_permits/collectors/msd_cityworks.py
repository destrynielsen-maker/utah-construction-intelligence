from __future__ import annotations

import json
import re
from datetime import UTC, date, datetime, timedelta
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import requests

from ..models import Permit
from .base import CollectionResult, new_session


SOURCE_KIND = "msd_cityworks_building_issuance"
_LOCAL_TIME = ZoneInfo("America/Denver")
_SERVICE_AREAS = {
    "BRIGHTON": "Brighton", "COPPERTON": "Copperton", "EMIGRATION CANYON": "Emigration Canyon",
    "KEARNS": "Kearns", "MAGNA": "Magna", "UNINCORPORATED": "Unincorporated Salt Lake County",
    "WHITE CITY": "White City",
}
_BUILDING_CATEGORIES = {
    "Residential Single Family": "SINGLE_FAMILY", "Residential Townhome": "MULTIFAMILY",
    "Residential Multi Family": "MULTIFAMILY", "Commercial New Construction": "COMMERCIAL",
}
_OFFICIAL_STATUS = {("ISSUED", "ISSUE"): "Issued", ("ISSUEDWCOM", "ISSUE"): "Issued", ("CLOSED", "DONE"): "Closed"}
_CASE_NUMBER = re.compile(r"[A-Z][A-Z\d-]{2,29}")
_EVIDENCE_FIELDS = (
    "case_number", "case_type_desc", "case_group", "case_status", "status_code", "date_accepted", "date_issued",
    "date_closed", "location", "city",
)
_PUBLISHER_FIELDS = {
    "CaObjectId": "objectid", "CaseNumber": "case_number", "CaseTypeDesc": "case_type_desc", "CaseGroup": "case_group",
    "CaseStatus": "case_status", "StatusCode": "status_code", "DateAccepted": "date_accepted", "DateIssued": "date_issued",
    "Location": "location", "IsIssued": "is_issued",
}
_DASHBOARD_FIELDS = ("objectid", "ca_object_id", *_EVIDENCE_FIELDS)


def _local_day(value: object) -> date | None:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        return None
    return datetime.fromtimestamp(value / 1000, UTC).astimezone(_LOCAL_TIME).date()


class MSDCityworksCollector:
    name = "Greater Salt Lake MSD Cityworks"
    issuing_authority = "Greater Salt Lake Municipal Services District"
    SCOPE_ID = "msd-cityworks-issued-building-90d-v2"
    interval_hours = 24
    layer_url = "https://maintain.unity.trimble.com/CLIENT_GreaterSaltLakeMSD/gis/1/1/rest/services/qe/FeatureServer/119"
    district_layer_url = "https://gis.msd.utah.gov/server/rest/services/MSD_Cityworks/FeatureServer/0"
    boundary_url = "https://gis.msd.utah.gov/server/rest/services/MSD_Municipalities/FeatureServer/0"
    landing_url = "https://www.msd.utah.gov/205/Building-Services"
    dashboard_url = "https://gslmsd.maps.arcgis.com/apps/dashboards/933465b1ebe44d528f8b48a8b91499cc"
    PAGE_SIZE = 250
    MAX_RECORDS = 5_000
    MAX_BOUNDARY_CASES = 10

    def collect(self, session: requests.Session | None = None, *, as_of: date | None = None) -> CollectionResult:
        session = session or new_session()
        as_of = as_of or datetime.now(_LOCAL_TIME).date()
        start = as_of - timedelta(days=90)
        end = as_of + timedelta(days=1)
        publisher_rows = self._rows(
            session, self.layer_url, start, end, tuple(_PUBLISHER_FIELDS), "CaseNumber", "CaObjectId",
        )
        published = [{name: row.get(field) for field, name in _PUBLISHER_FIELDS.items()} for row in publisher_rows]
        district_by_number = {}
        district_note = ""
        try:
            district_rows = self._rows(
                session, self.district_layer_url, start, end, _DASHBOARD_FIELDS, "case_number", "objectid",
            )
            district_by_number = {row["case_number"]: row for row in district_rows}
        except (requests.RequestException, ValueError):
            district_note = " The district dashboard copy was unavailable for corroboration."

        boundary_needed = [row["case_number"] for row in published if self._is_case_number(row["case_number"])
                           and not self._service_area(row, district_by_number.get(row["case_number"]))]
        boundary_hints = self._boundary_areas(session, boundary_needed)
        permits: list[Permit] = []
        matches = held = 0
        for row in published:
            number = row["case_number"]
            district_row = district_by_number.get(number)
            if district_row and not self._same_case(row, district_row):
                held += 1
                continue
            auth_area = self._service_area(row, district_row)
            coordinate_area = boundary_hints.get(number)
            permit = self._permit(row, start, as_of, district_row, auth_area or coordinate_area)
            if permit is None:
                held += 1
                continue
            if coordinate_area and not auth_area:
                permit.raw["service_area_evidence_url"] = self.boundary_url
            matches += district_row is not None
            permits.append(permit)
        if not permits:
            raise ValueError("MSD Cityworks returned no building rows with verified issuance and official identity")
        newest = max(permit.issued_date for permit in permits)
        note = (
            f"Partial coverage. District Cityworks Building register, {start} through {as_of}. "
            f"Reconciled {len(published)} source rows across the full date-filtered query. Verified {len(permits)} issued "
            f"building records through {newest}. Matched {matches} accepted records to the district dashboard copy. "
            f"Held {held} rows with unresolved status, identity or service area.{district_note}"
        )
        result = CollectionResult(self.name, permits, self.layer_url, note, scope_id=self.SCOPE_ID)
        result.coverage_metadata = {
            "report_scope": "Greater Salt Lake MSD, 90-day public Cityworks building issuance",
            "coverage_scope_note": "The bounded Cityworks Building query was reconciled. Districtwide completeness remains unverified.",
            "coverage_is_partial": True,
            "coverage_next_step": "Compare the public layer against a district-issued register for the same service areas and dates.",
            "requested_coverage_start": start.isoformat(), "requested_coverage_end": as_of.isoformat(),
            "raw_source_rows": len(published), "source_review_count": held,
        }
        return result

    @classmethod
    def _rows(cls, session: requests.Session, endpoint: str, start: date, end: date, fields: tuple[str, ...],
              case_field: str, object_field: str) -> list[dict]:
        group_field, issue_field = ("CaseGroup", "DateIssued") if case_field == "CaseNumber" else ("case_group", "date_issued")
        where = (f"{group_field} = 'Building' AND {issue_field} >= timestamp '{start} 00:00:00' "
                 f"AND {issue_field} < timestamp '{end} 00:00:00'")
        count = cls._query(session, endpoint, where=where, returnCountOnly="true").get("count")
        if type(count) is not int or not 0 < count <= cls.MAX_RECORDS:
            raise ValueError("MSD Cityworks returned an empty or unbounded building issuance count")
        rows: list[dict] = []
        seen_ids: set[str] = set()
        previous_object_id = 0
        for offset in range(0, count, cls.PAGE_SIZE):
            page = cls._query(
                session, endpoint, where=where, outFields=",".join(fields),
                orderByFields=f"{object_field} ASC", resultOffset=offset, resultRecordCount=cls.PAGE_SIZE,
            )
            features = page.get("features")
            if not isinstance(features, list) or len(features) != min(cls.PAGE_SIZE, count - offset):
                raise ValueError("MSD Cityworks page size disagrees with its bounded issuance count")
            if offset + len(features) == count and page.get("exceededTransferLimit"):
                raise ValueError("MSD Cityworks reported more building permits after the last expected page")
            for feature in features:
                row = feature["attributes"]
                number = str(row.get(case_field) or "").strip().upper()
                object_id = row.get(object_field)
                if type(object_id) is not int or object_id <= previous_object_id or number in seen_ids:
                    raise ValueError("MSD Cityworks issued records contain repeated or unordered identities")
                previous_object_id = object_id
                seen_ids.add(number)
                row[case_field] = number
                rows.append(row)
        return rows

    @classmethod
    def _query(cls, session: requests.Session, endpoint: str, **params) -> dict:
        response = session.get(f"{endpoint}/query", params={"f": "json", "returnGeometry": "false", **params}, timeout=30)
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict) or payload.get("error"):
            raise ValueError("MSD Cityworks did not return a usable ArcGIS query result")
        return payload

    @classmethod
    def _is_case_number(cls, number: object) -> bool:
        return isinstance(number, str) and bool(_CASE_NUMBER.fullmatch(number))

    @staticmethod
    def _same_case(published: dict, district_row: dict) -> bool:
        stable = ("case_type_desc", "date_issued", "location")
        return published["objectid"] == district_row.get("ca_object_id") and all(
            published[field] == district_row.get(field) for field in stable
        )

    @classmethod
    def _service_area(cls, row: dict, district_row: dict | None) -> str | None:
        if district_row and cls._same_case(row, district_row):
            city = _SERVICE_AREAS.get(district_row.get("city"))
            if city:
                return city
        parts = str(row["location"] or "").upper().rsplit(",", 2)
        return _SERVICE_AREAS.get(parts[-2].strip()) if len(parts) == 3 else None

    @classmethod
    def _boundary_areas(cls, session: requests.Session, cases: list[str]) -> dict[str, str]:
        if not 0 < len(cases) <= cls.MAX_BOUNDARY_CASES:
            return {}
        where = "CaseNumber IN (" + ",".join(f"'{case}'" for case in cases) + ")"
        points: dict[tuple[float, float], str | None] = {}
        by_case: dict[str, str] = {}
        try:
            locations = cls._query(session, cls.layer_url, where=where, outFields="CaseNumber",
                                   outSR=3857, returnGeometry="true")
            if locations.get("spatialReference", {}).get("wkid") not in {3857, 102100}:
                return {}
            for feature in locations.get("features", []):
                number = feature.get("attributes", {}).get("CaseNumber")
                geometry = feature.get("geometry") or {}
                if number not in cases or not all(isinstance(geometry.get(axis), (float, int)) for axis in ("x", "y")):
                    continue
                point = geometry["x"], geometry["y"]
                if point not in points:
                    places = cls._query(
                        session, cls.boundary_url, where="1=1", outFields="name", inSR=3857,
                        geometry=json.dumps({"x": point[0], "y": point[1]}), geometryType="esriGeometryPoint",
                        spatialRel="esriSpatialRelIntersects",
                    ).get("features", [])
                    points[point] = _SERVICE_AREAS.get(places[0].get("attributes", {}).get("name")) if len(places) == 1 else None
                if points[point]:
                    by_case[number] = points[point]
        except (requests.RequestException, ValueError):
            pass
        return by_case

    @staticmethod
    def _case_url(endpoint: str, number: str, number_field: str, fields: tuple[str, ...]) -> str:
        query = urlencode({"where": f"{number_field} = '{number}'", "outFields": ",".join(fields),
                           "returnGeometry": "false", "f": "pjson"})
        return f"{endpoint}/query?{query}"

    @classmethod
    def _permit(cls, fields: dict, start: date, as_of: date, district_row: dict | None, city: str | None) -> Permit | None:
        number = fields["case_number"]
        permit_type = fields.get("case_type_desc")
        location = str(fields.get("location") or "").strip()
        issued = _local_day(fields.get("date_issued"))
        status = _OFFICIAL_STATUS.get((fields.get("case_status"), fields.get("status_code")))
        if not (cls._is_case_number(number) and city and permit_type and location and status and issued and fields["is_issued"] == 1):
            return None
        if fields.get("case_group") != "Building" or not start <= issued <= as_of:
            raise ValueError("MSD Cityworks included a row outside the bounded Building issuance window")
        accepted = _local_day(fields.get("date_accepted"))
        closed = (
            _local_day(district_row.get("date_closed"))
            if district_row and (district_row.get("case_status"), district_row.get("status_code")) == ("CLOSED", "DONE")
            else None
        )
        record_url = cls._case_url(cls.layer_url, number, "CaseNumber", tuple(_PUBLISHER_FIELDS))
        corroboration = cls._case_url(cls.district_layer_url, number, "case_number", _EVIDENCE_FIELDS) if district_row else None
        return Permit(
            state="UT", jurisdiction=cls.issuing_authority, permit_number=number, issued_date=issued.isoformat(),
            permit_type=permit_type, address=location, source_name=cls.name,
            source_url=record_url, status=status,
            raw={
                "lead_stage": "PERMITTED", "date_semantics": "permit_issued_date", "source_kind": SOURCE_KIND,
                "issuing_authority": cls.issuing_authority, "district_service_area": city,
                "cityworks_case_status": fields["case_status"], "cityworks_status_code": fields["status_code"],
                "application_recorded_date": accepted.isoformat() if accepted and accepted <= issued else None,
                "application_date_semantics": "Cityworks application acceptance date",
                "closure_date": closed.isoformat() if status == "Closed" and closed and issued <= closed <= as_of else None,
                "record_url": record_url, "corroborating_source_url": corroboration,
                "district_dashboard_url": cls.dashboard_url, "new_building_category": _BUILDING_CATEGORIES.get(permit_type),
            },
        )

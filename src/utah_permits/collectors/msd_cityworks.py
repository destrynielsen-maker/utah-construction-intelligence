from __future__ import annotations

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


def _local_day(value: object) -> date | None:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        return None
    return datetime.fromtimestamp(value / 1000, UTC).astimezone(_LOCAL_TIME).date()


class MSDCityworksCollector:
    name = "Greater Salt Lake MSD Cityworks"
    issuing_authority = "Greater Salt Lake Municipal Services District"
    SCOPE_ID = "msd-cityworks-issued-building-90d-v1"
    interval_hours = 24
    layer_url = "https://gis.msd.utah.gov/server/rest/services/MSD_Cityworks/FeatureServer/0"
    landing_url = "https://www.msd.utah.gov/205/Building-Services"
    dashboard_url = "https://gslmsd.maps.arcgis.com/apps/dashboards/933465b1ebe44d528f8b48a8b91499cc"
    PAGE_SIZE = 250
    MAX_RECORDS = 5_000

    def collect(self, session: requests.Session | None = None, *, as_of: date | None = None) -> CollectionResult:
        session = session or new_session()
        as_of = as_of or datetime.now(_LOCAL_TIME).date()
        start = as_of - timedelta(days=90)
        end = as_of + timedelta(days=1)
        where = (
            f"case_group = 'Building' AND date_issued >= timestamp '{start} 00:00:00' "
            f"AND date_issued < timestamp '{end} 00:00:00'"
        )
        count = self._query(session, where=where, returnCountOnly="true").get("count")
        if type(count) is not int or not 0 < count <= self.MAX_RECORDS:
            raise ValueError("MSD Cityworks returned an empty or unbounded building issuance count")
        permits: dict[str, Permit] = {}
        seen_ids: set[str] = set()
        previous_object_id = 0
        held = 0
        for offset in range(0, count, self.PAGE_SIZE):
            page = self._query(
                session, where=where, outFields=",".join(("objectid", *_EVIDENCE_FIELDS)),
                orderByFields="objectid ASC", resultOffset=offset, resultRecordCount=self.PAGE_SIZE,
            )
            features = page.get("features")
            if not isinstance(features, list) or len(features) != min(self.PAGE_SIZE, count - offset):
                raise ValueError("MSD Cityworks page size disagrees with its bounded issuance count")
            if offset + len(features) == count and page.get("exceededTransferLimit"):
                raise ValueError("MSD Cityworks reported more building permits after the last expected page")
            for feature in features:
                fields = feature["attributes"]
                number = str(fields.get("case_number") or "").strip().upper()
                object_id = fields.get("objectid")
                if type(object_id) is not int or object_id <= previous_object_id or number in seen_ids:
                    raise ValueError("MSD Cityworks issued records contain repeated or unordered identities")
                previous_object_id = object_id
                seen_ids.add(number)
                permit = self._permit(fields, number, start, as_of)
                if permit is None:
                    held += 1
                else:
                    permits[number] = permit
        if not permits:
            raise ValueError("MSD Cityworks returned no building rows with verified issuance and official identity")
        newest = max(permit.issued_date for permit in permits.values())
        note = (
            f"Partial coverage. District Cityworks Building register, {start} through {as_of}. "
            f"Reconciled {count} source rows across the full date-filtered query. Verified {len(permits)} issued "
            f"building records through {newest}. Held {held} rows with an unresolved status or record field. "
            "The district serves seven areas. Current register completeness beyond this public layer remains unverified."
        )
        return CollectionResult(self.name, list(permits.values()), self.layer_url, note, scope_id=self.SCOPE_ID)

    @classmethod
    def _query(cls, session: requests.Session, **params) -> dict:
        response = session.get(f"{cls.layer_url}/query", params={"f": "json", "returnGeometry": "false", **params}, timeout=30)
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict) or payload.get("error"):
            raise ValueError("MSD Cityworks did not return a usable ArcGIS query result")
        return payload

    @classmethod
    def _permit(cls, fields: dict, number: str, start: date, as_of: date) -> Permit | None:
        city = _SERVICE_AREAS.get(fields.get("city"))
        permit_type = fields.get("case_type_desc")
        location = str(fields.get("location") or "").strip()
        issued = _local_day(fields.get("date_issued"))
        status = _OFFICIAL_STATUS.get((fields.get("case_status"), fields.get("status_code")))
        if not (_CASE_NUMBER.fullmatch(number) and city and permit_type and location and status and issued):
            return None
        if fields.get("case_group") != "Building" or not start <= issued <= as_of:
            raise ValueError("MSD Cityworks included a row outside the bounded Building issuance window")
        accepted = _local_day(fields.get("date_accepted"))
        closed = _local_day(fields.get("date_closed"))
        record_query = urlencode({
            "where": f"case_number = '{number}'", "outFields": ",".join(_EVIDENCE_FIELDS),
            "returnGeometry": "false", "f": "pjson",
        })
        return Permit(
            state="UT", jurisdiction=cls.issuing_authority, permit_number=number, issued_date=issued.isoformat(),
            permit_type=permit_type, address=location, source_name=cls.name,
            source_url=f"{cls.layer_url}/query?{record_query}", area=city, status=status,
            raw={
                "lead_stage": "PERMITTED", "date_semantics": "permit_issued_date", "source_kind": SOURCE_KIND,
                "issuing_authority": cls.issuing_authority, "district_service_area": city,
                "cityworks_case_status": fields["case_status"], "cityworks_status_code": fields["status_code"],
                "application_recorded_date": accepted.isoformat() if accepted and accepted <= issued else None,
                "application_date_semantics": "Cityworks application acceptance date",
                "closure_date": closed.isoformat() if status == "Closed" and closed and issued <= closed <= as_of else None,
                "district_dashboard_url": cls.dashboard_url, "new_building_category": _BUILDING_CATEGORIES.get(permit_type),
            },
        )

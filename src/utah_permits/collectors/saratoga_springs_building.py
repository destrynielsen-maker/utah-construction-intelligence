from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import requests

from .base import CollectionResult, new_session
from ..models import Permit


SOURCE_KIND = "saratoga_cityworks_building_permits"
_ISSUED_STATUS_PAIRS = {
    ("ISSUED", "ISSUE"), ("CLOSED", "CLOSED"), ("CANCELLED", "CLOSED"),
}
_CASE_NUMBER = re.compile(r"BD-\d{2}-\d+")
_FORMATTED_DATE = re.compile(r"\d{1,2}/\d{1,2}/\d{4}")
_NON_NEW_WORK = re.compile(
    r"\b(?:renovat\w*|remodel\w*|additions?|alterations?|demolitions?|"
    r"interior finish|tenant (?:finish|improvements?)|TI)\b",
    re.IGNORECASE,
)
_NEW_BUILD_CASE_TYPES = {
    "SFR-BLDNG": "SINGLE_FAMILY",
    "MFR-BLDNG": "MULTIFAMILY",
}
_OUT_FIELDS = (
    "ESRI_OID", "CA_OB_ID_INT", "CASE_NUMBER", "CASE_TYPE", "CASE_TYPE_DESC",
    "CASE_NAME", "CASE_STATUS", "STATUS_CODE", "DATE_PERMIT_ISSUE", "DATE_ISSUED",
    "LOCATION", "ADDRESS", "FULLADDR", "UNITSPRESENT",
)


@dataclass
class SaratogaSpringsBuildingResult(CollectionResult):
    query_start: str = ""
    query_end: str = ""
    period_reports: tuple[dict, ...] = ()
    rejected_case_reasons: dict[str, str] | None = None


class SaratogaSpringsBuildingCollector:
    name = "Saratoga Springs building permits"
    issuing_authority = "Saratoga Springs"
    SCOPE_ID = "cityworks-building-permits-rolling-90d-v1"
    interval_hours = 24
    landing_url = "https://www.saratogasprings-ut.gov/201/Building"
    source_url = (
        "https://utility.arcgis.com/usrsvcs/servers/573d52a3d77e4ced9cfdaf5a313c0033/"
        "rest/services/Cityworks/BuildingPermits/MapServer/13"
    )
    query_url = source_url + "/query"
    _MAX_MONTHLY_ROWS = 2000

    def collect(
        self, session: requests.Session | None = None, *, today: date | None = None,
    ) -> SaratogaSpringsBuildingResult:
        session = session or new_session()
        today = today or datetime.now(ZoneInfo("America/Denver")).date()
        window_start = today - timedelta(days=90)
        window_end = today + timedelta(days=1)
        reports = []
        rows = []
        cursor = window_start
        while cursor < window_end:
            following_month = (cursor.replace(day=28) + timedelta(days=4)).replace(day=1)
            limit = min(following_month, window_end)
            month_rows = self._read_period(session, cursor, limit)
            reports.append({
                "query_start": cursor.isoformat(),
                "query_end": (limit - timedelta(days=1)).isoformat(),
                "source_rows": len(month_rows),
            })
            rows.extend(month_rows)
            cursor = limit
        permits, rejected = self._parse_rows(rows, window_start, today)
        distinct_case_ids = {row.get("CASE_NUMBER") for row in rows if row.get("CASE_NUMBER")}
        empty_id_rows = sum(not row.get("CASE_NUMBER") for row in rows)
        join_rows = len(rows) - len(distinct_case_ids) - empty_id_rows
        qualifying = sum(bool(permit.raw["new_build_classification"]) for permit in permits)
        return SaratogaSpringsBuildingResult(
            self.name, permits, self.source_url,
            (
                f"Cityworks permit table queried {window_start} through {today}, including partial months. "
                f"{len(rows)} reconciled rows, {len(distinct_case_ids)} distinct case numbers, "
                f"{join_rows} repeated or child rows, {empty_id_rows} rows without a case number, "
                f"{len(rejected)} case numbers held for review. {qualifying} qualifying residential building "
                "permits. Scope covers the published Cityworks table."
            ),
            coverage_metadata={
                "report_scope": "Published Cityworks building permit table, rolling 90 days",
                "requested_coverage_start": window_start.isoformat(),
                "requested_coverage_end": today.isoformat(),
                "verified_coverage_start": window_start.isoformat(),
                "verified_coverage_end": today.isoformat(),
                "coverage_scope_note": "Monthly query counts reconcile within the published table. Citywide completeness is unverified.",
                "raw_source_rows": len(rows),
                "duplicate_or_child_rows": join_rows,
                "source_review_count": len(rejected) + empty_id_rows,
                "report_periods": reports,
            },
            scope_id=self.SCOPE_ID, query_start=window_start.isoformat(), query_end=today.isoformat(),
            period_reports=tuple(reports), rejected_case_reasons=rejected,
        )

    def _read_period(self, session: requests.Session, start: date, end: date) -> list[dict]:
        where = f"DATE_ISSUED >= date '{start}' AND DATE_ISSUED < date '{end}'"
        count = self._query(session, where=where, returnCountOnly="true").get("count")
        if type(count) is not int or not 0 <= count <= self._MAX_MONTHLY_ROWS:
            raise RuntimeError(f"Unexpected Saratoga Springs permit count for {start} through {end}")
        inventory = self._query(session, where=where, returnIdsOnly="true")
        object_ids = inventory.get("objectIds")
        if (
            inventory.get("objectIdFieldName") != "ESRI_OID"
            or not isinstance(object_ids, list)
            or any(type(key) is not int for key in object_ids)
            or len(set(object_ids)) != count
            or len(object_ids) != count
        ):
            raise RuntimeError(f"Saratoga Springs permit count and row IDs disagree for {start} through {end}")

        if count == 0:
            return []
        # ArcGIS generates row OIDs per query for this join. The source supports
        # a complete monthly page and rejects retrieval by those ephemeral IDs.
        page = self._query(
            session, where=where, outFields=",".join(_OUT_FIELDS),
            resultRecordCount=self._MAX_MONTHLY_ROWS,
        )
        features = page.get("features")
        if not isinstance(features, list) or page.get("exceededTransferLimit"):
            raise RuntimeError(f"Incomplete Saratoga Springs permit page for {start} through {end}")
        rows = [feature.get("attributes", {}) for feature in features]
        row_ids = [row.get("ESRI_OID") for row in rows]
        if len(rows) != count or any(type(oid) is not int for oid in row_ids) or len(set(row_ids)) != count:
            raise RuntimeError(f"Saratoga Springs permit page does not reconcile to its count for {start} through {end}")
        return rows

    @classmethod
    def _query(cls, session: requests.Session, **params) -> dict:
        response = session.get(
            cls.query_url, params={"f": "json", "returnGeometry": "false", **params}, timeout=(10, 40),
        )
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict) or data.get("error"):
            raise RuntimeError("Saratoga Springs Cityworks returned an ArcGIS query error")
        return data

    @classmethod
    def _parse_rows(cls, rows: list[dict], start: date, today: date) -> tuple[list[Permit], dict[str, str]]:
        grouped = defaultdict(list)
        for row in rows:
            if key := str(row.get("CASE_NUMBER") or "").strip():
                grouped[key].append(row)
        permits = []
        rejected = {}
        for number, group in sorted(grouped.items()):
            try:
                permits.append(cls._parse_case(number, group, start, today))
            except ValueError as exc:
                rejected[number] = str(exc)
        return permits, rejected

    @classmethod
    def _parse_case(cls, number: str, group: list[dict], start: date, today: date) -> Permit:
        if not _CASE_NUMBER.fullmatch(number):
            raise ValueError("Unrecognized building case number")
        attributes = group[0]
        shared_fields = (
            "CA_OB_ID_INT", "CASE_NAME", "CASE_TYPE", "CASE_TYPE_DESC", "CASE_STATUS",
            "STATUS_CODE", "DATE_PERMIT_ISSUE", "DATE_ISSUED", "LOCATION",
        )
        if any(row.get(field) != attributes.get(field) for row in group for field in shared_fields):
            raise ValueError("Conflicting parent case facts in the published rows")
        status = str(attributes.get("CASE_STATUS") or "").strip()
        status_code = str(attributes.get("STATUS_CODE") or "").strip()
        if (status, status_code) not in _ISSUED_STATUS_PAIRS:
            raise ValueError("Status and status code do not confirm issuance or issued history")
        reported_date = str(attributes.get("DATE_PERMIT_ISSUE") or "").strip()
        if not _FORMATTED_DATE.fullmatch(reported_date):
            raise ValueError("Missing or malformed official issue date")
        issued_date = datetime.strptime(reported_date, "%m/%d/%Y").date()
        timestamp = attributes.get("DATE_ISSUED")
        try:
            date_in_query = datetime.fromtimestamp(timestamp / 1000, timezone.utc).date()
        except (TypeError, ValueError, OverflowError, OSError) as exc:
            raise ValueError("Missing or malformed ArcGIS issue date") from exc
        if issued_date != date_in_query or not start <= issued_date <= today:
            raise ValueError("Official issue date disagrees with the ArcGIS date or requested period")

        case_type = str(attributes.get("CASE_TYPE") or "").strip()
        work_type = str(attributes.get("CASE_TYPE_DESC") or "").strip()
        if not case_type or not work_type:
            raise ValueError("Missing official permit type")
        project_name = str(attributes.get("CASE_NAME") or "").strip()
        new_build_classification = _NEW_BUILD_CASE_TYPES.get(case_type)
        if _NON_NEW_WORK.search(f"{work_type} {project_name}"):
            new_build_classification = None
        # Full addresses are linked unit/address records. Preserve independently
        # reported counts per address without summing a possibly partial join.
        child_facts = set()
        for row in group:
            child_address = str(row.get("FULLADDR") or "").strip()
            child_units = row.get("UNITSPRESENT")
            if child_address:
                child_facts.add((child_address, child_units if type(child_units) is int and child_units > 0 else None))
        children = [
            {"address": address, "reported_units": units}
            for address, units in sorted(child_facts, key=lambda fact: (fact[0], fact[1] or 0))
        ]
        case_address = str(attributes.get("LOCATION") or "").strip()
        distinct_addresses = {address for address, _ in child_facts}
        if not case_address and len(distinct_addresses) == 1:
            case_address = next(iter(distinct_addresses))
        if not case_address:
            address_fields = {str(row.get("ADDRESS") or "").strip() for row in group} - {""}
            if len(address_fields) == 1:
                case_address = next(iter(address_fields))
        units = (
            children[0]["reported_units"] if len(children) == 1 and new_build_classification == "SINGLE_FAMILY"
            else None
        )
        evidence = urlencode({
            "where": f"CASE_NUMBER = '{number}'", "outFields": ",".join(_OUT_FIELDS),
            "returnGeometry": "false", "f": "pjson",
        })
        return Permit(
            "UT", cls.issuing_authority, number, issued_date.isoformat(), work_type, case_address,
            "Saratoga Springs Cityworks", f"{cls.query_url}?{evidence}",
            project_name=project_name or None, status=status, units=units,
            raw={
                "source_kind": SOURCE_KIND, "lead_stage": "PERMITTED", "date_semantics": "permit_issued_date",
                "cityworks_case_type": case_type, "official_status_code": status_code,
                "new_build_classification": new_build_classification,
                "linked_unit_addresses": children,
            },
        )

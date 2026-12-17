from __future__ import annotations

import json
import os
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from .agency_exports import EXPORT_KIND, REGISTER_ERRORS, configured_exports, merge_register, read_register, register_name
from .classify import classify_permit
from .collectors.alpine import AlpineCollector
from .collectors.american_fork import AmericanForkCollector, AmericanForkNoticesCollector
from .collectors.bountiful import BountifulCollector
from .collectors.cache_county import CacheCountyCollector
from .collectors.cedar_hills import CedarHillsCollector
from .collectors.centerville import CentervilleCollector
from .collectors.clinton import ClintonCollector
from .collectors.draper import DraperCollector
from .collectors.eagle_mountain import EagleMountainCollector
from .collectors.farmington import FarmingtonCollector
from .collectors.fruit_heights import FruitHeightsCollector
from .collectors.herriman import HerrimanCollector
from .collectors.highland import HighlandCollector
from .collectors.kaysville import KaysvilleCollector
from .collectors.layton import LaytonCollector
from .collectors.lehi import LehiCollector
from .collectors.lindon import LindonCollector
from .collectors.logan import LoganIssuedCollector
from .collectors.mapleton import MapletonCollector
from .collectors.msd_cityworks import MSDCityworksCollector
from .collectors.north_salt_lake import NorthSaltLakeCollector
from .collectors.ogden import OgdenCollector
from .collectors.orem import OremCollector
from .collectors.payson import PaysonCollector
from .collectors.pleasant_grove import PleasantGroveCollector
from .collectors.provo import ProvoCollector
from .collectors.riverton import RivertonCollector
from .collectors.riverton_issued import RivertonIssuedCollector
from .collectors.salem import SalemCollector
from .collectors.salt_lake_city import SaltLakeCityCollector
from .collectors.sandy import SandyCollector
from .collectors.santaquin import SantaquinCollector
from .collectors.saratoga_springs import SaratogaSpringsCollector
from .collectors.saratoga_springs_building import SaratogaSpringsBuildingCollector
from .collectors.south_jordan import SouthJordanCollector
from .collectors.south_salt_lake import SouthSaltLakeCollector
from .collectors.spanish_fork import SpanishForkCollector
from .collectors.springville import SpringvilleCollector
from .collectors.springville_issued import SpringvilleIssuedCollector
from .collectors.summit_county import SummitCountyCollector
from .collectors.syracuse import SyracuseCollector
from .collectors.vineyard import VineyardCollector
from .collectors.vineyard_issued import VineyardIssuedCollector
from .collectors.west_bountiful import WestBountifulCollector
from .collectors.west_jordan import WestJordanCollector
from .collectors.woods_cross import WoodsCrossCollector
from .construction_type import collect_construction_type
from .coverage import planning_collectors
from .dashboard import write_public_data
from .feeds import write_all_feeds
from .models import Permit
from .permit_events import PermitEventLedger
from .public_contract import COVERAGE_METADATA_FIELDS, mountain_date
from .reconcile import alternate_permit_ids, reconcile_permit
from .storage import load_permits, save_permits


COLLECTORS = [
    ProvoCollector(),
    OremCollector(),
    SummitCountyCollector(),
    MSDCityworksCollector(),
    SouthSaltLakeCollector(),
    OgdenCollector(),
    CacheCountyCollector(),
    LoganIssuedCollector(),
    LehiCollector(),
    SaratogaSpringsCollector(),
    SaratogaSpringsBuildingCollector(),
    EagleMountainCollector(),
    AmericanForkCollector(),
    AmericanForkNoticesCollector(),
    SpanishForkCollector(),
    SpringvilleCollector(),
    SpringvilleIssuedCollector(),
    PleasantGroveCollector(),
    VineyardCollector(),
    VineyardIssuedCollector(),
    PaysonCollector(),
    MapletonCollector(),
    SalemCollector(),
    SantaquinCollector(),
    HighlandCollector(),
    AlpineCollector(),
    CedarHillsCollector(),
    LindonCollector(),
    DraperCollector(),
    SandyCollector(),
    SouthJordanCollector(),
    HerrimanCollector(),
    RivertonCollector(),
    RivertonIssuedCollector(),
    WestJordanCollector(),
    SaltLakeCityCollector(),
    LaytonCollector(),
    FarmingtonCollector(),
    KaysvilleCollector(),
    FruitHeightsCollector(),
    ClintonCollector(),
    SyracuseCollector(),
    CentervilleCollector(),
    BountifulCollector(),
    WoodsCrossCollector(),
    NorthSaltLakeCollector(),
    WestBountifulCollector(),
    *planning_collectors(),
]

SOURCE_FRESHNESS_DAYS = {
    "Provo": 10,
    "Orem": 40,
    "Summit County": 21,
    "Greater Salt Lake MSD Cityworks": 21,
    "Ogden": 50,
    "South Salt Lake": 50,
    "Cache County building permits": 14,
    "Logan issued permits": 50,
    "Lehi": 21,
    "Saratoga Springs": 45,
    "Saratoga Springs building permits": 14,
    "Eagle Mountain": 30,
    "American Fork": 30,
    "Spanish Fork": 14,
    "Springville": 30,
    "Springville issued permit reports": 50,
    "Pleasant Grove": 30,
    "Vineyard": 30,
    "Vineyard issued permits": 50,
    "Payson": 30,
    "Mapleton": 45,
    "Salem": 45,
    "Santaquin": 30,
    "Highland": 45,
    "Alpine": 30,
    "Cedar Hills": 45,
    "Lindon": 30,
    "Draper": 30,
    "Sandy": 30,
    "South Jordan": 30,
    "Herriman": 30,
    "Riverton": 30,
    "Riverton issued permits": 50,
    "West Jordan": 30,
    "Salt Lake City": 30,
    "Layton": 30,
    "Farmington": 30,
    "Kaysville": 45,
    "Fruit Heights": 60,
    "Clinton": 60,
    "Syracuse": 60,
    "Centerville": 90,
    "Bountiful": 120,
    "Woods Cross": 45,
    "North Salt Lake": 60,
    "West Bountiful": 60,
}

VOLUME_WARNING_DROP = 0.50
VOLUME_DEGRADED_DROP = 0.80
VOLUME_BASELINE_MIN = 20


def _site_base_url() -> str:
    configured = os.environ.get("SITE_BASE_URL", "").strip()
    if configured:
        return configured.rstrip("/") + "/"
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if "/" in repo:
        owner, name = repo.split("/", 1)
        return f"https://{owner}.github.io/{name}/"
    return "https://example.invalid/utah-construction-intelligence/"


def _load_previous_sources(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return {
        str(item.get("source")): item
        for item in payload.get("sources", [])
        if item.get("source")
    }


def _valid_dates(permits: list[Permit]) -> list[str]:
    values: list[str] = []
    for permit in permits:
        value = permit.issued_date
        if not value:
            continue
        try:
            parsed = date.fromisoformat(value)
        except ValueError:
            continue
        values.append(parsed.isoformat())
    return values


def _freshness_reference(newest_day: str | None, latest_month: str | None) -> str | None:
    if not latest_month:
        return newest_day
    year, month = map(int, latest_month.split("-"))
    month_end = date(year, month, monthrange(year, month)[1]).isoformat()
    return max(newest_day or "", month_end)


def _freshness(source: str, newest_date: str | None, as_of: date) -> tuple[str, int | None, int]:
    threshold = SOURCE_FRESHNESS_DAYS.get(source, 30)
    if not newest_date:
        return "unknown", None, threshold
    age = max(0, (as_of - date.fromisoformat(newest_date)).days)
    return ("fresh" if age <= threshold else "stale"), age, threshold


def _freshness_scope(source: str, issuer: str) -> str:
    return source if source in SOURCE_FRESHNESS_DAYS else issuer


def _eligible_issued_keys(permits, as_of: date) -> set[str]:
    earliest = (as_of - timedelta(days=90)).isoformat()
    return {permit.key for permit in permits if permit.qualifies and permit.has_issue_date
            and permit.raw.get("publication_scope") != "historical"
            and permit.address.strip() and not (permit.is_completed or permit.is_inactive)
            and earliest <= permit.issued_date <= as_of.isoformat()}


def _last_good_volume(previous: dict) -> dict:
    if "last_good_scope_id" in previous:
        return {key: previous.get(key) for key in (
            "last_good_scope_id", "last_good_records_seen",
            "last_good_issued_records_seen", "last_good_accepted_at",
        )}
    # The previous schema kept one attempted count. Only promote an earlier
    # complete read when migrating that schema.
    accepted = previous.get("status") in {"healthy", "stale"} and previous.get("technical_status") == "ok"
    return {
        "last_good_scope_id": previous.get("scope_id"),
        "last_good_records_seen": previous.get("records_seen") if accepted else None,
        "last_good_issued_records_seen": previous.get("issued_records_seen") if accepted else None,
        "last_good_accepted_at": previous.get("last_success_at") if accepted else None,
    }


def _prior_issued_keys(previous: dict, legacy_current: set[str] | None = None) -> set[str]:
    return set(previous.get("accepted_issued_keys", legacy_current or set()))


def _source_observations(health: dict, previous: dict, observed: set[str] | None = None,
                         legacy_current: set[str] | None = None, quarantined=()) -> set[str]:
    prior = _prior_issued_keys(previous, legacy_current)
    if observed is not None and health["status"] == "healthy" and health.get("issuance_status") == "ok":
        health["issued_observation_status"] = "observed"
        held = prior.intersection(quarantined)
        health["quarantined_issued_keys"] = sorted(held)
        return observed | held
    if observed is None and health["status"] == "healthy" and health.get("freshness_status") == "fresh":
        health["issued_observation_status"] = "cached" if prior else "unavailable"
        return prior
    health["issued_observation_status"] = "retained" if prior else (
        "observed" if health.get("issuance_status") == "ok" else "unavailable"
    )
    if prior:
        health["freshness_status"] = "stale"
    return prior


def _legacy_current_keys(path: Path, existing: dict[str, Permit]) -> dict[str, set[str]]:
    try:
        rows = json.loads(path.read_text(encoding="utf-8")).get("permits", [])
    except (OSError, json.JSONDecodeError):
        return {}
    by_source: dict[str, set[str]] = {}
    for row in rows:
        if row["key"] not in existing or not row.get("current_collection"):
            continue
        permit = existing[row["key"]]
        source = register_name(permit.jurisdiction) if permit.raw.get("source_kind") == EXPORT_KIND else permit.jurisdiction
        by_source.setdefault(source, set()).add(permit.key)
    return by_source


def _volume_health(records_seen: int, previous_records_seen: int | None) -> tuple[str, float | None]:
    if not previous_records_seen or previous_records_seen < VOLUME_BASELINE_MIN:
        return "normal", None
    change_pct = ((records_seen - previous_records_seen) / previous_records_seen) * 100
    drop = max(0.0, (previous_records_seen - records_seen) / previous_records_seen)
    if drop >= VOLUME_DEGRADED_DROP:
        return "degraded", change_pct
    if drop >= VOLUME_WARNING_DROP:
        return "warning", change_pct
    return "normal", change_pct


def _project_activity_dates(projects: list[Permit]) -> dict:
    snapshots = [permit for permit in projects if permit.raw.get("date_semantics") == "source_snapshot_date"]
    dated_activity = [permit for permit in projects if permit.raw.get("date_semantics") != "source_snapshot_date"]
    construction = [permit for permit in dated_activity if permit.raw.get("lead_stage") == "CONSTRUCTION"
                    and permit.raw.get("date_semantics") != "reported_permit_expiration_date"]
    return {
        "latest_project_date": max(_valid_dates(dated_activity), default=None),
        "latest_construction_date": max(_valid_dates(construction), default=None),
        "project_snapshot_date": max(_valid_dates(snapshots), default=None),
    }


def _successful_source_status(
    result,
    qualified_count: int,
    previous: dict | None,
    generated_at: str,
    as_of: date,
    *,
    records_seen: int | None = None,
) -> dict:
    records_seen = len(result.permits) if records_seen is None else records_seen
    issued = [permit for permit in result.permits if permit.has_verified_issuance]
    projects = [permit for permit in result.permits if not permit.has_verified_issuance]
    dates = [value for value in _valid_dates([p for p in issued if p.has_issue_date]) if value <= as_of.isoformat()]
    months = [month for p in issued if (month := p.issued_month) and month <= as_of.isoformat()[:7]]
    has_issuance = bool(dates or months)
    latest_month = max(months, default=None)
    issuance_error = getattr(result, "issuance_error", None)
    project_activity = _project_activity_dates(projects)
    newest = max(dates) if dates else None
    oldest = min(dates) if dates else None
    issuer = getattr(result, "issuing_authority", result.source)
    freshness_scope = _freshness_scope(result.source, issuer)
    freshness_status, age_days, threshold = _freshness(freshness_scope, _freshness_reference(newest, latest_month), as_of)
    latest_project = project_activity["latest_project_date"]
    if not issued and latest_project:
        freshness_status, _, _ = _freshness(freshness_scope, latest_project, as_of)
    scope_id = getattr(result, "scope_id", None)
    previous = previous or {}
    baseline = _last_good_volume(previous)
    same_scope = baseline["last_good_scope_id"] == scope_id
    previous_count = baseline["last_good_records_seen"] if same_scope else None
    volume_status, change_pct = _volume_health(len(result.permits), previous_count)
    previous_issued = baseline["last_good_issued_records_seen"] if same_scope else None
    issued_volume, issued_change_pct = _volume_health(len(issued), previous_issued)
    if issued_volume == "degraded" or (issued_volume == "warning" and volume_status == "normal"):
        volume_status = issued_volume
    last_complete_issuance = previous.get("last_issuance_success_at") or (
        previous.get("last_success_at") if previous.get("issued_records_seen") else None
    )
    issuance_missing = not has_issuance and bool(last_complete_issuance)
    incomplete = bool(issuance_error or issuance_missing or volume_status != "normal")
    if incomplete or not has_issuance:
        newest = previous.get("newest_permit_date") or newest
        oldest = previous.get("oldest_permit_date") or oldest
        latest_month = previous.get("latest_issued_month") or latest_month
        if incomplete and last_complete_issuance:
            freshness_status, age_days, threshold = _freshness(
                freshness_scope, _freshness_reference(newest, latest_month), as_of,
            )
            freshness_status = "stale"
    complete_read = bool(result.permits) and not incomplete
    if complete_read:
        baseline = {
            "last_good_scope_id": scope_id,
            "last_good_records_seen": len(result.permits),
            "last_good_issued_records_seen": len(issued),
            "last_good_accepted_at": generated_at,
        }

    if issuance_error or issuance_missing:
        status = "degraded"
    elif volume_status == "degraded":
        status = "degraded"
    elif volume_status == "warning":
        status = "warning"
    elif not result.permits:
        status = "no_data"
    elif freshness_status == "stale":
        status = "stale"
    else:
        status = "healthy"

    notes = [result.note] if result.note else []
    if age_days is not None and age_days > threshold:
        label = "Latest verified issue month ended" if latest_month and _freshness_reference(newest, latest_month) != newest else "Newest permit was issued"
        notes.append(f"{label} {age_days} days ago. Freshness threshold is {threshold} days.")
    if volume_status in {"warning", "degraded"} and change_pct is not None:
        notes.append(f"Accepted record volume changed {change_pct:.1f}% from the last complete read of this scope.")
    if issued_volume in {"warning", "degraded"} and issued_change_pct is not None:
        notes.append(f"Issued volume changed {issued_change_pct:.1f}% from the last complete read of this scope.")
    if not result.permits:
        notes.append("No records were accepted from this attempt. Official activity totals are unknown.")
    elif issuance_missing and not issuance_error:
        notes.append("This attempt did not verify the previously collected issuance.")

    return {
        "source": result.source,
        "issuing_authority": issuer,
        "scope_id": scope_id,
        "status": status,
        "technical_status": "ok",
        "freshness_status": freshness_status,
        "volume_status": volume_status,
        "records_seen": records_seen,
        "records_accepted": len(result.permits),
        "qualifying_records": qualified_count,
        "issued_records_seen": len(issued),
        "issued_month_records_seen": len(months),
        "latest_issued_month": latest_month,
        "issuance_status": (
            "error" if issuance_error else
            "incomplete" if incomplete and (has_issuance or issuance_missing) else
            "ok" if has_issuance else "unavailable"
        ),
        "last_issuance_success_at": generated_at if has_issuance and complete_read else last_complete_issuance,
        "project_records_seen": len(projects),
        "newest_permit_date": newest,
        "attempted_latest_issue_date": max(dates, default=None),
        "oldest_permit_date": oldest,
        **project_activity,
        "days_since_newest_permit": age_days,
        "freshness_threshold_days": threshold,
        "previous_records_seen": previous_count,
        "record_count_change_pct": None if change_pct is None else round(change_pct, 1),
        "last_attempt_at": generated_at,
        "last_success_at": generated_at if complete_read else previous.get("last_success_at"),
        "cached_data_available": bool(result.permits or previous.get("cached_data_available") or last_complete_issuance),
        **baseline,
        "source_url": result.source_url,
        "note": " ".join(notes),
    }


def _failed_source_status(
    collector,
    exc: Exception,
    previous: dict | None,
    existing: dict[str, Permit],
    generated_at: str,
    as_of: date,
) -> dict:
    issuer = getattr(collector, "issuing_authority", collector.name)
    previous_issuance = previous or {}
    if "accepted_issued_keys" in previous_issuance:
        cached = [existing[key] for key in previous_issuance["accepted_issued_keys"] if key in existing]
    else:
        cached = [p for p in existing.values() if p.jurisdiction == issuer]
    if previous_issuance.get("latest_issued_month"):
        cached.extend(p for p in existing.values() if p.jurisdiction == issuer and p.issued_month)
    project_activity = _project_activity_dates([permit for permit in cached if not permit.has_verified_issuance])
    project_activity = {field: value or previous_issuance.get(field) for field, value in project_activity.items()}
    cached_dates = [value for value in _valid_dates([permit for permit in cached if permit.has_issue_date])
                    if value <= as_of.isoformat()]
    newest = max(filter(None, [*cached_dates, previous_issuance.get("newest_permit_date")]), default=None)
    oldest = min(filter(None, [*cached_dates, previous_issuance.get("oldest_permit_date")]), default=None)
    latest_month = previous_issuance.get("latest_issued_month")
    freshness_status, age_days, threshold = _freshness(
        _freshness_scope(collector.name, issuer), _freshness_reference(newest, latest_month), as_of,
    )
    if not (newest or latest_month) and project_activity["latest_project_date"]:
        freshness_status, _, _ = _freshness(
            _freshness_scope(collector.name, issuer), project_activity["latest_project_date"], as_of,
        )
    last_success = (previous or {}).get("last_success_at")
    cached_available = bool(cached or last_success)
    status = "degraded" if cached_available else "error"

    note = f"{type(exc).__name__}: {exc}"
    if cached_available:
        note = f"Live collection failed; cached permits retained. {note}"

    return {
        "source": collector.name,
        "issuing_authority": issuer,
        "scope_id": previous_issuance.get("scope_id", getattr(collector, "SCOPE_ID", None)),
        "status": status,
        "technical_status": "error",
        "freshness_status": "stale" if newest or latest_month else freshness_status,
        "volume_status": "unknown",
        "records_seen": 0,
        "records_accepted": 0,
        "qualifying_records": 0,
        "issued_records_seen": 0,
        "project_records_seen": 0,
        "issued_month_records_seen": 0,
        "latest_issued_month": latest_month,
        "cached_records": len(cached),
        "cached_qualifying_records": sum(permit.qualifies for permit in cached),
        "newest_permit_date": newest,
        "attempted_latest_issue_date": None,
        "oldest_permit_date": oldest,
        **project_activity,
        "days_since_newest_permit": age_days,
        "freshness_threshold_days": threshold,
        "previous_records_seen": (previous or {}).get("records_seen"),
        "record_count_change_pct": None,
        "last_attempt_at": generated_at,
        "last_success_at": last_success,
        "issuance_status": "error" if newest or latest_month else "unavailable",
        "last_issuance_success_at": previous_issuance.get("last_issuance_success_at") or (
            last_success if previous_issuance.get("issued_records_seen") else None
        ),
        "cached_data_available": cached_available,
        **_last_good_volume(previous_issuance),
        **{field: previous_issuance[field] for field in COVERAGE_METADATA_FIELDS if field in previous_issuance},
        "source_url": getattr(
            collector,
            "layer_url",
            getattr(
                collector,
                "pdf_url",
                getattr(
                    collector,
                    "landing_url",
                    getattr(collector, "notices_url", getattr(collector, "applications_url", "")),
                ),
            ),
        ),
        "note": note,
    }


def _apply_observations(existing: dict[str, Permit], staged: dict[str, Permit], health: dict) -> None:
    if health["status"] in {"healthy", "stale"}:
        existing.update(staged)
        return
    # An incomplete report does not establish membership. It can still give
    # explicit official closure or completion for a previously accepted permit.
    for key, permit in staged.items():
        old = existing.get(key)
        if old and old.has_issue_date and permit.has_issue_date and (permit.is_completed or permit.is_inactive):
            existing[key] = permit


def _stage_direct_observations(result, existing: dict[str, Permit], observed_at: str):
    reported: dict[str, Permit] = {}
    quarantined = set()
    observations = result.permits
    if getattr(result, "scope_id", None) == SaltLakeCityCollector.SCOPE_ID and result.source == SaltLakeCityCollector.name:
        observations = SaltLakeCityCollector.bind_petitions(observations, existing)
    for permit in observations:
        duplicate = reported.get(permit.key)
        if duplicate and (duplicate.issued_date, duplicate.issued_month, duplicate.address, duplicate.status) != (
            permit.issued_date, permit.issued_month, permit.address, permit.status
        ):
            quarantined.add(permit.key)
        else:
            reported.setdefault(permit.key, permit)
    jurisdictions = {permit.jurisdiction for permit in reported.values()}
    nearby = (permit for permit in existing.values() if permit.jurisdiction in jurisdictions)
    quarantined.update(alternate_permit_ids([*nearby, *reported.values()]))
    staged = {}
    issues = {}
    for key, permit in reported.items():
        if key in quarantined:
            issues[key] = "Conflicting duplicate or alternate permit number."
            continue
        if permit.has_verified_issuance and getattr(result, "issuance_error", None):
            continue
        canonical, reason = reconcile_permit(permit, existing.get(key), observed_at)
        if canonical is None:
            issues[key] = reason
        else:
            staged[key] = canonical
    return staged, [reported[key] for key in staged], issues


def _collect_exports(root, existing, previous_sources, generated_at, as_of, legacy_by_source=None):
    exports = configured_exports(root)
    for health in previous_sources.values():
        if health.get("source_kind") == EXPORT_KIND:
            exports.setdefault(health["issuing_authority"], None)

    for authority, config in sorted(exports.items()):
        source = register_name(authority)
        previous = previous_sources.get(source) or {}
        legacy_current = (legacy_by_source or {}).get(source)
        try:
            if config is None:
                raise FileNotFoundError("Export is absent from the agency register manifest")
            register = read_register(root, config, as_of)
            if not register.permits:
                raise ValueError("No confirmed permit or application rows passed validation")
            max_age = config.get("expected_refresh_days", 40)
            if type(max_age) is not int or not 1 <= max_age <= 180:
                raise ValueError("expected_refresh_days must be between 1 and 180")
            unchanged = register.sha256 == previous.get("file_sha256")
            observed_on = previous.get("source_observed_on") if unchanged else register.observed_on
            observed_at = f"{observed_on}T00:00:00+00:00"
            for permit in register.permits:
                permit.raw["source_observed_on"] = observed_on
            working = dict(existing)
            updated, clashes = merge_register(register.permits, working, observed_at)
            conflicting_numbers = {clash["permit_number"] for clash in clashes}
            result = SimpleNamespace(
                source=authority, permits=[p for p in register.permits
                                          if p.permit_number not in conflicting_numbers],
                source_url=config["source_url"], scope_id="agency-register-v1",
                note=f"Agency file dated {observed_on}. {len(register.review) + len(clashes)} rows or matches held for review.",
            )
            qualified = sum(classify_permit(permit).qualifies for permit in result.permits)
            health = _successful_source_status(result, qualified, previous, generated_at, as_of,
                                               records_seen=len(register.permits) + len(register.review))
            if unchanged:
                health["last_success_at"] = previous.get("last_success_at")
                health["last_issuance_success_at"] = previous.get("last_issuance_success_at")
                health["last_good_accepted_at"] = previous.get("last_good_accepted_at") or previous.get("last_success_at")
            if (as_of - date.fromisoformat(observed_on)).days > max_age:
                health.update(status="stale", freshness_status="stale")
                health["note"] += f" The expected {max_age}-day update is overdue."
            health.update(file_sha256=register.sha256, source_observed_on=observed_on,
                          review_count=len(register.review) + len(clashes),
                          review_records=[*register.review, *clashes])
            reported_keys = {permit.key for permit in result.permits if permit.has_issue_date}
            _apply_observations(existing, {permit.key: permit for permit in updated}, health)
            keys = _source_observations(
                health, previous, None if unchanged else reported_keys, legacy_current,
                quarantined=(permit.key for permit in register.permits if permit.permit_number in conflicting_numbers),
            )
        except REGISTER_ERRORS as exc:
            collector = SimpleNamespace(name=authority, landing_url=(config or {}).get("source_url", previous.get("source_url", "")))
            prior = _prior_issued_keys(previous, legacy_current)
            cached = {key: p for key, p in existing.items() if key in prior or p.raw.get("source_kind") == EXPORT_KIND}
            health = _failed_source_status(collector, exc, previous, cached, generated_at, as_of)
            health.update(file_sha256=previous.get("file_sha256"), source_observed_on=previous.get("source_observed_on"))
            keys = _source_observations(health, previous, legacy_current=legacy_current)
        health.update(source=source, issuing_authority=authority, source_kind=EXPORT_KIND, current_issued_leads=len(keys))
        health["accepted_issued_keys"] = sorted(keys)
        yield health, keys


def _needs_coverage_metadata(collector, previous: dict) -> bool:
    fields = getattr(collector, "required_coverage_metadata", ())
    return (
        previous.get("technical_status") == "ok" and previous.get("issuance_status") == "ok"
        and any(previous.get(field) is None for field in fields)
    )


def _needs_scheduled_issuance_check(previous: dict, scheduled: bool) -> bool:
    return (scheduled and not previous.get("last_scheduled_issuance_attempt_at")
            and bool(previous.get("issued_records_seen") or previous.get("last_issuance_success_at")))


def _record_scheduled_issuance_health(health: dict, previous: dict, scheduled: bool, generated_at: str) -> None:
    for field in ("last_scheduled_issuance_attempt_at", "last_scheduled_issuance_success_at"):
        if previous.get(field):
            health[field] = previous[field]
    if scheduled and (health.get("issued_records_seen") or health.get("last_issuance_success_at")):
        health["last_scheduled_issuance_attempt_at"] = generated_at
        if (health.get("issued_records_seen") and health.get("issuance_status", "ok") == "ok"
                and health.get("issued_observation_status") not in {"cached", "retained"}):
            health["last_scheduled_issuance_success_at"] = generated_at


def run(root: Path) -> dict:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    generated_at = now.isoformat()
    as_of = mountain_date(now)
    store_path = root / "data" / "permits.json"
    public_dir = root / "public"
    previous_sources = _load_previous_sources(public_dir / "data" / "sources.json")
    existing = load_permits(store_path)
    before = existing.copy()
    ledger = PermitEventLedger.load(root / "data" / "permit_events.json")
    previous_event_count = len(ledger.events)
    legacy_by_source = _legacy_current_keys(public_dir / "data" / "permits.json", existing)
    source_observations: list[tuple[dict, set[str]]] = []
    total_collected = 0
    scheduled = os.environ.get("GITHUB_EVENT_NAME") == "schedule"

    for collector in COLLECTORS:
        previous = previous_sources.get(collector.name, {})
        legacy_current = legacy_by_source.get(collector.name)
        interval = getattr(collector, "interval_hours", None)
        if (interval and previous.get("polling_interval_hours") == interval and previous.get("last_attempt_at")
                and previous.get("scope_id") == collector.SCOPE_ID
                and not _needs_coverage_metadata(collector, previous)
                and not _needs_scheduled_issuance_check(previous, scheduled)):
            previous_attempt = datetime.fromisoformat(previous["last_attempt_at"])
            if now - previous_attempt < timedelta(hours=interval):
                health = dict(previous)
                newest = _freshness_reference(health.get("newest_permit_date"), health.get("latest_issued_month"))
                if newest:
                    scope = _freshness_scope(collector.name, getattr(collector, "issuing_authority", collector.name))
                    freshness, age, _ = _freshness(scope, newest, as_of)
                    if health.get("issuance_status") not in {"error", "incomplete"}:
                        health["freshness_status"] = freshness
                    health["days_since_newest_permit"] = age
                    if freshness == "stale" and health["status"] == "healthy":
                        health["status"] = "stale"
                keys = _source_observations(health, previous, legacy_current=legacy_current)
                health["polling_interval_hours"] = interval
                source_observations.append((health, keys))
                continue
        try:
            result = collector.collect()
            total_collected += len(result.permits)
            staged, reported, issues = _stage_direct_observations(result, existing, generated_at)
            qualified_count = sum(classify_permit(permit).qualifies for permit in staged.values())
            accepted = SimpleNamespace(
                source=collector.name, issuing_authority=getattr(collector, "issuing_authority", collector.name),
                permits=reported, note=result.note, source_url=result.source_url,
                scope_id=getattr(result, "scope_id", None), issuance_error=getattr(result, "issuance_error", None),
            )
            health = _successful_source_status(accepted, qualified_count, previous, generated_at, as_of,
                                               records_seen=len(result.permits))
            metadata = getattr(result, "coverage_metadata", {})
            health.update({field: metadata[field] for field in COVERAGE_METADATA_FIELDS if field in metadata})
            health["review_count"] = len(issues)
            if issues:
                health["note"] += f" {len(issues)} conflicting permit identities were held for review."
                locations = {permit.key: permit.source_url for permit in result.permits if permit.key in issues}
                health["review_records"] = [
                    {"key": key, "reason": reason, "observed_at": generated_at, "source_url": locations[key],
                     "previous_source_url": existing[key].source_url if key in existing else None}
                    for key, reason in sorted(issues.items())
                ]
            _apply_observations(existing, staged, health)
            observed = {permit.key for permit in reported if permit.has_issue_date}
            keys = _source_observations(health, previous, observed, legacy_current, quarantined=issues)
        except Exception as exc:
            health = _failed_source_status(collector, exc, previous, existing, generated_at, as_of)
            keys = _source_observations(health, previous, legacy_current=legacy_current)
        _record_scheduled_issuance_health(health, previous, scheduled, generated_at)
        health["polling_interval_hours"] = interval
        source_observations.append((health, keys))

    for health, keys in _collect_exports(root, existing, previous_sources, generated_at, as_of, legacy_by_source):
        _record_scheduled_issuance_health(health, previous_sources.get(health["source"], {}), scheduled, generated_at)
        source_observations.append((health, keys))

    permits = list(existing.values())
    for permit in permits:
        classify_permit(permit)
        collect_construction_type(permit)
        old = before.get(permit.key)
        if old is not permit:
            ledger.observe(old, permit, generated_at, historical=permit.raw.get("publication_scope") == "historical")

    eligible = _eligible_issued_keys(permits, as_of)
    observed_issued_keys = set()
    retained_issued_keys = set()
    source_status = []
    for health, candidates in source_observations:
        keys = eligible & candidates
        retained = keys if health.get("issued_observation_status") == "retained" else (
            keys.intersection(health.get("quarantined_issued_keys", ()))
        )
        health["current_issued_leads"] = len(keys)
        health["retained_issued_leads"] = len(retained)
        health["accepted_issued_keys"] = sorted(keys)
        retained_issued_keys.update(retained)
        observed_issued_keys.update(keys - retained)
        source_status.append(health)
    current_issued_keys = observed_issued_keys | retained_issued_keys
    retained_issued_keys -= observed_issued_keys

    save_permits(store_path, permits, generated_at)
    visible_keys = write_public_data(public_dir, permits, source_status, generated_at, current_issued_keys,
                                     retained_issued_keys=retained_issued_keys)
    ledger.publish(public_dir / "data", generated_at, visible_keys=visible_keys)
    ledger.save()
    write_all_feeds(public_dir / "feeds", [permit for permit in permits if permit.key in current_issued_keys],
                    _site_base_url(), retained_issued_keys=retained_issued_keys)

    return {
        "generated_at": generated_at,
        "total_collected_this_run": total_collected,
        "total_stored": len(permits),
        "qualifying_stored": sum(p.qualifies for p in permits),
        "new_permit_events": len(ledger.events) - previous_event_count,
        "sources": source_status,
    }

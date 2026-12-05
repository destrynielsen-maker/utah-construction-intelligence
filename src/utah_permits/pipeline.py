from __future__ import annotations

import json
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from .agency_exports import EXPORT_KIND, REGISTER_ERRORS, configured_exports, merge_register, read_register, register_name
from .classify import classify_permit
from .collectors.alpine import AlpineCollector
from .collectors.american_fork import AmericanForkCollector
from .collectors.bountiful import BountifulCollector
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
from .collectors.mapleton import MapletonCollector
from .collectors.north_salt_lake import NorthSaltLakeCollector
from .collectors.ogden import OgdenCollector
from .collectors.orem import OremCollector
from .collectors.payson import PaysonCollector
from .collectors.pleasant_grove import PleasantGroveCollector
from .collectors.provo import ProvoCollector
from .collectors.riverton import RivertonCollector
from .collectors.salem import SalemCollector
from .collectors.salt_lake_city import SaltLakeCityCollector
from .collectors.sandy import SandyCollector
from .collectors.santaquin import SantaquinCollector
from .collectors.saratoga_springs import SaratogaSpringsCollector
from .collectors.south_jordan import SouthJordanCollector
from .collectors.south_salt_lake import SouthSaltLakeCollector
from .collectors.spanish_fork import SpanishForkCollector
from .collectors.springville import SpringvilleCollector
from .collectors.summit_county import SummitCountyCollector
from .collectors.syracuse import SyracuseCollector
from .collectors.vineyard import VineyardCollector
from .collectors.west_bountiful import WestBountifulCollector
from .collectors.west_jordan import WestJordanCollector
from .collectors.woods_cross import WoodsCrossCollector
from .construction_type import collect_construction_type
from .coverage import planning_collectors
from .dashboard import write_public_data
from .feeds import write_all_feeds
from .models import Permit
from .storage import load_permits, save_permits


COLLECTORS = [
    ProvoCollector(),
    OremCollector(),
    SummitCountyCollector(),
    SouthSaltLakeCollector(),
    OgdenCollector(),
    LehiCollector(),
    SaratogaSpringsCollector(),
    EagleMountainCollector(),
    AmericanForkCollector(),
    SpanishForkCollector(),
    SpringvilleCollector(),
    PleasantGroveCollector(),
    VineyardCollector(),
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
    "Ogden": 50,
    "South Salt Lake": 50,
    "Lehi": 21,
    "Saratoga Springs": 45,
    "Eagle Mountain": 30,
    "American Fork": 30,
    "Spanish Fork": 14,
    "Springville": 30,
    "Pleasant Grove": 30,
    "Vineyard": 30,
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


def _freshness(source: str, newest_date: str | None, as_of: date) -> tuple[str, int | None, int]:
    threshold = SOURCE_FRESHNESS_DAYS.get(source, 30)
    if not newest_date:
        return "unknown", None, threshold
    age = (as_of - date.fromisoformat(newest_date)).days
    return ("fresh" if age <= threshold else "stale"), age, threshold


def _current_source_keys(permits, health: dict, as_of: date) -> set[str]:
    if health["freshness_status"] != "fresh" or health["status"] not in {"healthy", "warning"}:
        return set()
    earliest = (as_of - timedelta(days=90)).isoformat()
    return {permit.key for permit in permits if permit.qualifies and permit.has_issue_date
            and permit.address.strip() and not (permit.is_completed or permit.is_inactive)
            and earliest <= permit.issued_date <= as_of.isoformat()}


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
    construction = [permit for permit in dated_activity if permit.raw.get("lead_stage") == "CONSTRUCTION"]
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
) -> dict:
    records_seen = len(result.permits)
    issued = [permit for permit in result.permits if permit.has_issue_date]
    projects = [permit for permit in result.permits if not permit.has_issue_date]
    dates = [value for value in _valid_dates(issued) if value <= as_of.isoformat()]
    issuance_error = getattr(result, "issuance_error", None)
    project_activity = _project_activity_dates(projects)
    newest = max(dates) if dates else None
    oldest = min(dates) if dates else None
    freshness_status, age_days, threshold = _freshness(result.source, newest, as_of)
    latest_project = project_activity["latest_project_date"]
    if issuance_error:
        newest = (previous or {}).get("newest_permit_date")
        oldest = (previous or {}).get("oldest_permit_date")
        freshness_status, age_days, threshold = _freshness(result.source, newest, as_of)
    elif not issued and latest_project:
        freshness_status, _, _ = _freshness(result.source, latest_project, as_of)
    scope_id = getattr(result, "scope_id", None)
    previous_scope = (previous or {}).get("scope_id")
    previous_count = (
        (previous or {}).get("records_seen")
        if previous is not None and previous_scope == scope_id
        else None
    )
    volume_status, change_pct = _volume_health(records_seen, previous_count)

    if issuance_error:
        status = "degraded"
    elif records_seen == 0:
        status = "no_data"
    elif freshness_status == "stale":
        status = "stale"
    elif volume_status == "degraded":
        status = "degraded"
    elif volume_status == "warning":
        status = "warning"
    else:
        status = "healthy"

    notes = [result.note] if result.note else []
    if freshness_status == "stale" and age_days is not None:
        notes.append(f"Newest permit is {age_days} days old; threshold is {threshold} days.")
    if volume_status in {"warning", "degraded"} and change_pct is not None:
        notes.append(f"Record volume changed {change_pct:.1f}% from the previous run.")
    if records_seen == 0:
        notes.append("Collector completed but returned zero records.")

    return {
        "source": result.source,
        "scope_id": scope_id,
        "status": status,
        "technical_status": "ok",
        "freshness_status": freshness_status,
        "volume_status": volume_status,
        "records_seen": records_seen,
        "qualifying_records": qualified_count,
        "issued_records_seen": len(issued),
        "issuance_status": "error" if issuance_error else "ok" if dates else "unavailable",
        "last_issuance_success_at": generated_at if dates else (
            (previous or {}).get("last_issuance_success_at") or
            ((previous or {}).get("last_success_at") if (previous or {}).get("issued_records_seen") else None)
        ),
        "project_records_seen": len(projects),
        "newest_permit_date": newest,
        "oldest_permit_date": oldest,
        **project_activity,
        "days_since_newest_permit": age_days,
        "freshness_threshold_days": threshold,
        "previous_records_seen": previous_count,
        "record_count_change_pct": None if change_pct is None else round(change_pct, 1),
        "last_attempt_at": generated_at,
        "last_success_at": generated_at,
        "cached_data_available": records_seen > 0,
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
    cached = [p for p in existing.values() if p.jurisdiction == collector.name]
    project_activity = _project_activity_dates([permit for permit in cached if not permit.has_issue_date])
    cached_dates = [value for value in _valid_dates([permit for permit in cached if permit.has_issue_date])
                    if value <= as_of.isoformat()]
    previous_issuance = previous or {}
    newest = max(filter(None, [*cached_dates, previous_issuance.get("newest_permit_date")]), default=None)
    oldest = min(filter(None, [*cached_dates, previous_issuance.get("oldest_permit_date")]), default=None)
    freshness_status, age_days, threshold = _freshness(collector.name, newest, as_of)
    last_success = (previous or {}).get("last_success_at")
    cached_available = bool(cached or last_success)
    status = "degraded" if cached_available else "error"

    cached_qualifying = 0
    for permit in cached:
        classify_permit(permit)
        cached_qualifying += int(permit.qualifies)

    note = f"{type(exc).__name__}: {exc}"
    if cached_available:
        note = f"Live collection failed; cached permits retained. {note}"

    return {
        "source": collector.name,
        "scope_id": getattr(collector, "SCOPE_ID", (previous or {}).get("scope_id")),
        "status": status,
        "technical_status": "error",
        "freshness_status": freshness_status,
        "volume_status": "unknown",
        "records_seen": 0,
        "qualifying_records": 0,
        "cached_records": len(cached),
        "cached_qualifying_records": cached_qualifying,
        "newest_permit_date": newest,
        "oldest_permit_date": oldest,
        **project_activity,
        "days_since_newest_permit": age_days,
        "freshness_threshold_days": threshold,
        "previous_records_seen": (previous or {}).get("records_seen"),
        "record_count_change_pct": None,
        "last_attempt_at": generated_at,
        "last_success_at": last_success,
        "issuance_status": "error" if newest else "unavailable",
        "last_issuance_success_at": previous_issuance.get("last_issuance_success_at") or (
            last_success if previous_issuance.get("issued_records_seen") else None
        ),
        "cached_data_available": cached_available,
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


def _collect_exports(root, existing, previous_sources, generated_at, as_of):
    exports = configured_exports(root)
    for health in previous_sources.values():
        if health.get("source_kind") == EXPORT_KIND:
            exports.setdefault(health["issuing_authority"], None)

    for authority, config in sorted(exports.items()):
        source = register_name(authority)
        previous = previous_sources.get(source) or {}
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
            updated, clashes = merge_register(register.permits, existing, observed_at)
            conflicting_numbers = {clash["permit_number"] for clash in clashes}
            result = SimpleNamespace(
                source=authority, permits=[p for p in register.permits
                                          if p.permit_number not in conflicting_numbers],
                source_url=config["source_url"], scope_id="agency-register-v1",
                note=f"Agency file dated {observed_on}. {len(register.review) + len(clashes)} rows or matches held for review.",
            )
            qualified = sum(classify_permit(permit).qualifies for permit in result.permits)
            health = _successful_source_status(result, qualified, previous, generated_at, as_of)
            if unchanged:
                health["last_success_at"] = previous.get("last_success_at")
                health["last_issuance_success_at"] = previous.get("last_issuance_success_at")
            if (as_of - date.fromisoformat(observed_on)).days > max_age:
                health.update(status="stale", freshness_status="stale")
                health["note"] += f" The expected {max_age}-day update is overdue."
            health.update(file_sha256=register.sha256, source_observed_on=observed_on,
                          review_count=len(register.review) + len(clashes))
            keys = _current_source_keys(updated, health, as_of)
        except REGISTER_ERRORS as exc:
            collector = SimpleNamespace(name=authority, landing_url=(config or {}).get("source_url", previous.get("source_url", "")))
            cached = {key: p for key, p in existing.items() if p.raw.get("source_kind") == EXPORT_KIND}
            health = _failed_source_status(collector, exc, previous, cached, generated_at, as_of)
            health.update(file_sha256=previous.get("file_sha256"), source_observed_on=previous.get("source_observed_on"))
            keys = set()
        health.update(source=source, issuing_authority=authority, source_kind=EXPORT_KIND, current_issued_leads=len(keys))
        yield health, keys


def _needs_scheduled_issuance_check(previous: dict, scheduled: bool) -> bool:
    return (scheduled and not previous.get("last_scheduled_issuance_attempt_at")
            and bool(previous.get("issued_records_seen") or previous.get("last_issuance_success_at")))


def _record_scheduled_issuance_health(health: dict, previous: dict, scheduled: bool, generated_at: str) -> None:
    for field in ("last_scheduled_issuance_attempt_at", "last_scheduled_issuance_success_at"):
        if previous.get("scope_id") == health.get("scope_id") and previous.get(field):
            health[field] = previous[field]
    if scheduled and (health.get("issued_records_seen") or health.get("last_issuance_success_at")):
        health["last_scheduled_issuance_attempt_at"] = generated_at
        if health.get("issued_records_seen"):
            health["last_scheduled_issuance_success_at"] = generated_at


def run(root: Path) -> dict:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    generated_at = now.isoformat()
    as_of = now.date()
    store_path = root / "data" / "permits.json"
    public_dir = root / "public"
    previous_sources = _load_previous_sources(public_dir / "data" / "sources.json")
    existing = load_permits(store_path)
    source_status: list[dict] = []
    total_collected = 0
    current_issued_keys = set()
    scheduled = os.environ.get("GITHUB_EVENT_NAME") == "schedule"

    for collector in COLLECTORS:
        previous = previous_sources.get(collector.name)
        interval = getattr(collector, "interval_hours", None)
        if (interval and previous and previous.get("last_attempt_at")
                and previous.get("scope_id") == collector.SCOPE_ID
                and not _needs_scheduled_issuance_check(previous, scheduled)):
            previous_attempt = datetime.fromisoformat(previous["last_attempt_at"])
            if now - previous_attempt < timedelta(hours=interval):
                health = dict(previous)
                newest = health.get("newest_permit_date")
                if newest:
                    freshness, age, _ = _freshness(collector.name, newest, as_of)
                    health.update(freshness_status=freshness, days_since_newest_permit=age)
                    if freshness == "stale" and health["technical_status"] == "ok":
                        health["status"] = "stale"
                    last_success = health.get("last_success_at")
                    latest_rows = (p for p in existing.values()
                                   if p.jurisdiction == collector.name and p.last_seen_at == last_success)
                    keys = _current_source_keys(latest_rows, health, as_of)
                    health["current_issued_leads"] = len(keys)
                    current_issued_keys.update(keys)
                source_status.append(health)
                continue
        try:
            result = collector.collect()
            total_collected += len(result.permits)
            qualified_count = 0
            for permit in result.permits:
                classify_permit(permit)
                if permit.qualifies:
                    qualified_count += 1
                old = existing.get(permit.key)
                permit.first_seen_at = old.first_seen_at if old and old.first_seen_at else generated_at
                permit.last_seen_at = generated_at
                existing[permit.key] = permit
            health = _successful_source_status(result, qualified_count, previous, generated_at, as_of)
            source_status.append(health)
            source_leads = _current_source_keys(result.permits, health, as_of)
            current_issued_keys.update(source_leads)
            health["current_issued_leads"] = len(source_leads)
        except Exception as exc:
            health = _failed_source_status(collector, exc, previous, existing, generated_at, as_of)
            source_status.append(health)
        _record_scheduled_issuance_health(health, previous or {}, scheduled, generated_at)

    for health, keys in _collect_exports(root, existing, previous_sources, generated_at, as_of):
        _record_scheduled_issuance_health(health, previous_sources.get(health["source"], {}), scheduled, generated_at)
        source_status.append(health)
        current_issued_keys.update(keys)

    permits = list(existing.values())
    for permit in permits:
        classify_permit(permit)
        collect_construction_type(permit)

    save_permits(store_path, permits, generated_at)
    write_public_data(public_dir, permits, source_status, generated_at, current_issued_keys)
    write_all_feeds(public_dir / "feeds", [permit for permit in permits if permit.key in current_issued_keys],
                    _site_base_url())

    return {
        "generated_at": generated_at,
        "total_collected_this_run": total_collected,
        "total_stored": len(permits),
        "qualifying_stored": sum(p.qualifies for p in permits),
        "sources": source_status,
    }

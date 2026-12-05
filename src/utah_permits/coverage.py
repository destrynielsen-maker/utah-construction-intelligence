from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from .collectors.planning_notices import PlanningNoticeCollector
from .models import Permit


_INVENTORY = json.loads(Path(__file__).with_name("utah_jurisdictions.json").read_text(encoding="utf-8"))


def planning_collectors() -> list[PlanningNoticeCollector]:
    return [PlanningNoticeCollector(name, body, _INVENTORY.get("planning_attachments", {}).get(name))
            for name, body in _INVENTORY["planning_bodies"].items()]


def write_coverage(data_dir: Path, source_status: list[dict], permits: list[Permit], projects: list[Permit],
                   current_keys: set[str], generated_at: str) -> None:
    health = {entry["source"]: entry for entry in source_status}
    issued = Counter()
    latest = {}
    for permit in permits:
        if permit.qualifies and permit.has_issue_date:
            issued[permit.jurisdiction] += 1
            latest[permit.jurisdiction] = max(latest.get(permit.jurisdiction, ""), permit.issued_date)
    current = Counter(p.jurisdiction for p in permits if p.key in current_keys)
    activity = Counter(p.jurisdiction for p in projects)
    rows = []
    for authority_type in ("county", "municipality"):
        for name in sorted(set(_INVENTORY[authority_type]) |
                           {p for p in health if p.endswith(" County") == (authority_type == "county")}):
            status = health.get(name, {})
            rows.append({
                "name": name, "type": authority_type, "source_status": status.get("status"),
                "counties": [name] if authority_type == "county" else _INVENTORY["municipal_counties"].get(name, []),
                "source_url": status.get("source_url") or _INVENTORY["candidate_sources"].get(name),
                "issued_records": issued[name], "current_issued": current[name], "planning_records": activity[name],
                "latest_issuance": status.get("newest_permit_date") or latest.get(name),
                "gap": _INVENTORY["notes"].get(name),
            })
    (data_dir / "coverage.json").write_text(
        json.dumps({"generated_at": generated_at, "jurisdictions": rows}, indent=2), encoding="utf-8",
    )

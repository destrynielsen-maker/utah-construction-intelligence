from __future__ import annotations

import argparse
import json
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree as ET


def _read(path: Path, field: str):
    return json.loads(path.read_text(encoding="utf-8"))[field]


def verify(root: Path, baseline: Path) -> dict:
    stored = _read(root / "data" / "permits.json", "permits")
    stored_by_id = {row["key"]: row for row in stored}
    before = {row["key"]: row for row in _read(baseline, "permits")}
    if len(stored_by_id) != len(stored) or before.keys() - stored_by_id.keys():
        raise ValueError("Permit history has missing or duplicate identifiers")
    for key, old in before.items():
        if old.get("first_seen_at") and old["first_seen_at"] != stored_by_id[key].get("first_seen_at"):
            raise ValueError(f"First observation was changed for {key}")

    public = root / "public"
    rows = _read(public / "data" / "permits.json", "permits")
    rows_by_id = {row["key"]: row for row in rows}
    if len(rows_by_id) != len(rows) or rows_by_id.keys() - stored_by_id.keys():
        raise ValueError("Dashboard contains duplicate or unknown permit IDs")
    current = [row for row in rows if row["current_collection"]]
    if any(row["record_stage"] != "issued" for row in current):
        raise ValueError("Current records include a stage other than issued")
    categories = {"new-construction": None, "single-family": "SINGLE_FAMILY", "multifamily": "MULTIFAMILY",
                  "commercial": "COMMERCIAL", "top-opportunities": None}
    totals = {}
    for name, category in categories.items():
        top = name == "top-opportunities"
        candidates = [row for row in current if (category is None or row["classification"] == category)
                      and (not top or row["score"] >= 30)]
        sort_keys = ("score", "issued_date", "key") if top else ("issued_date", "score", "key")
        candidates.sort(key=lambda row: tuple(row[key] for key in sort_keys), reverse=True)
        entries = ET.parse(public / "feeds" / f"{name}.xml").findall("./channel/item")
        if [item.findtext("guid") for item in entries] != [row["key"] for row in candidates[:500]]:
            raise ValueError(f"{name} does not match the dashboard's current permits, stable IDs or rank order")
        for item, row in zip(entries, candidates):
            target = urlsplit(item.findtext("link"))
            guid = row["key"]
            if not target.path.endswith("/permit.html") or parse_qs(target.query).get("id") != [guid]:
                raise ValueError(f"{name} has a missing permit-detail link for {guid}")
            if parsedate_to_datetime(item.findtext("pubDate")).date().isoformat() != row["issued_date"]:
                raise ValueError(f"{name} has a publication date different from the official issue date for {guid}")
        totals[name] = len(entries)
    return {"stored": len(stored), "new_stored": len(stored_by_id.keys() - before.keys()),
            "dashboard": len(rows), "rss": totals}


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify Utah history and published RSS against dashboard data")
    parser.add_argument("baseline", type=Path)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    print(json.dumps(verify(args.root, args.baseline), indent=2))


if __name__ == "__main__":
    main()

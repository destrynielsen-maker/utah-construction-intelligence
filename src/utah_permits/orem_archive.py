"""Stage Orem's official 2025 permit report without changing live collection."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from .classify import classify_permit
from .collectors.orem import OremCollector
from .storage import load_permits, save_permits


SOURCE = "https://orem.gov/wp-content/uploads/2026/01/Building-Permits-Jan-Dec-2025.pdf"


def backfill(root: Path, report: Path, *, save: bool = False) -> dict:
    content = report.read_bytes()
    rows = OremCollector.parse_pdf(content, SOURCE)
    if {row.issued_date[:7] for row in rows} != {f"2025-{month:02d}" for month in range(1, 13)}:
        raise ValueError("The report must contain all twelve months of 2025")
    unique = {}
    conflicts = set()
    for permit in rows:
        if not re.fullmatch(r"\d{2}-\d{3,6}", permit.permit_number):
            continue
        previous = unique.setdefault(permit.key, permit)
        if ((previous.issued_date, previous.permit_type, previous.address, previous.valuation, previous.contractor)
                != (permit.issued_date, permit.permit_type, permit.address, permit.valuation, permit.contractor)):
            conflicts.add(permit.key)
    store = root / "data" / "permits.json"
    existing = load_permits(store)
    observed_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    additions = []
    for key, permit in unique.items():
        if key in conflicts or key in existing or not classify_permit(permit).qualifies or not permit.address:
            continue
        permit.raw["source_kind"] = "archived_issued_permit_report"
        permit.first_seen_at = permit.last_seen_at = observed_at
        existing[key] = permit
        additions.append(permit)
    if save and additions:
        save_permits(store, existing.values(), observed_at)
    return {"document_sha256": hashlib.sha256(content).hexdigest(),
            "source_rows": len(rows), "held_for_review": sorted(conflicts),
            "new_permit_ids": sorted(permit.key for permit in additions),
            "new_valuation": round(sum(p.valuation or 0 for p in additions), 2)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    print(json.dumps(backfill(args.root, args.report, save=args.save), indent=2))


if __name__ == "__main__":
    main()

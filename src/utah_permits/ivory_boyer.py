"""Compare a downloaded Ivory-Boyer monthly extract to confirmed individual permits."""
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path

from .coverage import known_authorities
from .models import Permit
from .storage import load_permits


METRICS = {"issued_permits", "authorized_units", "reported_valuation"}
CATEGORIES = {"SINGLE_FAMILY", "MULTIFAMILY", "COMMERCIAL"}


def compare(permits: list[Permit], extract: Path) -> list[dict]:
    buckets = defaultdict(list)
    for permit in {permit.key: permit for permit in permits}.values():
        if permit.has_issue_date and permit.qualifies and permit.issued_date:
            buckets[permit.jurisdiction, permit.issued_date[:7], permit.classification].append(permit)
    authorities = known_authorities()
    results = []
    seen = set()
    with extract.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            authority, month, category, metric = (row[k].strip() for k in ("authority", "month", "category", "metric"))
            if (authority not in authorities or date.fromisoformat(month + "-01").isoformat()[:7] != month
                    or category not in CATEGORIES or metric not in METRICS
                    or (metric == "authorized_units" and category == "COMMERCIAL")):
                raise ValueError("Use the matching issuer, month (YYYY-MM), construction category and metric")
            expected = Decimal(row["value"].replace(",", "").strip())
            bucket = (authority, month, category)
            if bucket + (metric,) in seen or not expected.is_finite() or expected < 0:
                raise ValueError("Monthly extract contains a duplicate or invalid total")
            if metric != "reported_valuation" and expected != expected.to_integral_value():
                raise ValueError("Permit and unit totals must be whole numbers")
            seen.add(bucket + (metric,))
            records = buckets[bucket]
            amounts = [getattr(p, {"authorized_units": "units", "reported_valuation": "valuation"}[metric])
                       for p in records] if metric != "issued_permits" else [1] * len(records)
            missing_fields = amounts.count(None)
            observed = sum((Decimal(str(amount)) for amount in amounts if amount is not None), Decimal(0))
            if expected > observed:
                finding = "incomplete_fields" if missing_fields else "possible_coverage_gap"
            elif expected < observed:
                finding = "check_reporting_scope"
            else:
                finding = "incomplete_fields" if missing_fields else "matches"
            results.append({"authority": authority, "month": month, "category": category, "metric": metric,
                            "reference_value": str(expected), "observed_value": str(observed),
                            "individual_records": len(records), "records_missing_metric": missing_fields,
                            "finding": finding})
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("extract", type=Path)
    parser.add_argument("--store", type=Path, default=Path("data/permits.json"))
    args = parser.parse_args()
    permits = list(load_permits(args.store).values())
    print(json.dumps(compare(permits, args.extract), indent=2))


if __name__ == "__main__":
    main()

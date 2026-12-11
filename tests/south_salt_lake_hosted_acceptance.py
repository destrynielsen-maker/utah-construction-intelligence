"""Read the city's public reports and replay them against an isolated history snapshot."""

from datetime import date
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from unittest.mock import patch

from utah_permits import pipeline
from utah_permits.collectors.south_salt_lake import SouthSaltLakeCollector
from utah_permits.storage import load_permits


ROOT = Path(__file__).resolve().parents[1]
NOVEMBER_REPORT = "https://sslc.gov/ArchiveCenter/ViewFile/Item/433"
NOVEMBER_SHA256 = "7e5f2fef79f8c687b81ebd4cbfc3cde5a9ef245a5f6e85576d588098729939e6"


def records(path):
    return {key: permit.issued_date for key, permit in load_permits(path).items()}


def current_source(root):
    sources = json.loads((root / "public/data/sources.json").read_text(encoding="utf-8"))["sources"]
    return next(row for row in sources if row["source"] == SouthSaltLakeCollector.name)


def main():
    collector = SouthSaltLakeCollector()
    result = collector.collect(today=date(2026, 12, 11))
    periods = result.coverage_metadata["report_periods"]
    assert [(p["period_end"], p["reported_total"]) for p in periods] == [
        ("2026-11-30", 38), ("2026-10-31", 23), ("2026-09-30", 30),
    ], periods
    assert periods[0]["source_url"] == NOVEMBER_REPORT and periods[0]["pdf_sha256"] == NOVEMBER_SHA256
    permits = {permit.key: permit.issued_date for permit in result.permits}
    assert len(permits) == len(result.permits) == 91
    november = {key: issued for key, issued in permits.items() if issued.startswith("2026-11")}
    assert len(november) == 38 and min(november.values()) == "2026-11-02"
    assert november["UT:SOUTH SALT LAKE:CTI26-806"] == "2026-11-30"
    assert permits["UT:SOUTH SALT LAKE:CBP26-414"] == "2026-10-09"

    files = ("data/permits.json", "data/permit_events.json", "public/data/permits.json", "public/data/sources.json")
    with TemporaryDirectory() as directory:
        temporary = Path(directory)
        for relative in files:
            target = temporary / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            copyfile(ROOT / relative, target)
        history = temporary / "data/permits.json"
        before = records(history)
        # Only the ephemeral collector instance skips its polling window.
        with patch.object(pipeline, "COLLECTORS", [collector]), patch.object(collector, "interval_hours", None):
            with patch.object(collector, "collect", return_value=result):
                pipeline.run(temporary)
                accepted = records(history)
                pipeline.run(temporary)
                assert records(history) == accepted
                successful = current_source(temporary)
            with patch.object(collector, "collect", side_effect=RuntimeError("Isolated report failure")):
                pipeline.run(temporary)
                assert records(history) == accepted
                failed = current_source(temporary)
        assert before.items() <= accepted.items()
        assert permits.items() <= accepted.items()
        assert successful["technical_status"] == "ok" and successful["newest_permit_date"] == "2026-11-30"
        assert failed["technical_status"] == "error" and failed["last_success_at"] == successful["last_success_at"]

    print(json.dumps({"report_periods": periods, "november_ids_and_dates": november,
                      "previous_permits_preserved": len(before), "repeat_duplicate_count": 0,
                      "failed_pull_preserved_accepted_history": True}, indent=2))


if __name__ == "__main__":
    main()

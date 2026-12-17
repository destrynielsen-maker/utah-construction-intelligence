"""Read three official Utah agendas twice, then verify only in an isolated checkout copy."""
import csv
from datetime import datetime
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree

from utah_permits import pipeline
from utah_permits.collectors.salt_lake_city import SaltLakeCityCollector as City
from utah_permits.storage import load_permits
from utah_permits.verify_publication import verify

ROOT = Path(__file__).resolve().parents[1]
CASES = {
    "00591": ("2026-10-28", "1116059"),
    "00683": ("2026-10-28", "1116059"),
    "00649": ("2026-11-18", "1120971"),
    "00682": ("2026-11-18", "1120971"),
    "00887": ("2026-12-09", "1126122"),
}
CONTROLS = {f"UT:SALT LAKE CITY:SLC-PLAN-PLNPCM2026-{case}":
            (day, f"https://www.utah.gov/pmn/sitemap/notice/{notice}.html")
            for case, (day, notice) in CASES.items()}


def rss(root):
    return {path.name: [(item.findtext("guid"), item.findtext("pubDate"), item.findtext("link"))
                        for item in ElementTree.parse(path).findall("./channel/item")]
            for path in (root / "public/feeds").glob("*.xml")}


def main():
    collector = City()
    pulls = [collector.collect(), collector.collect()]
    for result in pulls:
        assert len(result.permits) == len(CONTROLS)
        assert {row.key: (row.issued_date, row.source_url) for row in result.permits} == CONTROLS
        assert all(not row.has_verified_issuance and "PLNPCM2026-00611" not in row.raw["petition_numbers"]
                   for row in result.permits)
    assert pulls[0].permits == pulls[1].permits
    baseline = ROOT / "data/permits.json"
    prior = load_permits(baseline)
    original_rss = rss(ROOT)
    assert len(original_rss) == 5 and all(original_rss.values())
    snapshot = json.loads((ROOT / "public/data/sources.json").read_bytes())

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls.fromisoformat(snapshot["generated_at"]).astimezone(tz)

    def other_sources(*_args):
        # Hold the other issuers and rolling publication date fixed. No other source is polled.
        for source in snapshot["sources"]:
            if source["source"] != City.name:
                yield dict(source), set(source["accepted_issued_keys"])

    with TemporaryDirectory() as folder, patch.object(pipeline, "COLLECTORS", [collector]), \
            patch.object(pipeline, "_collect_exports", other_sources), patch.object(pipeline, "datetime", Clock), \
            patch.object(collector, "interval_hours", None), \
            patch.object(collector, "collect", side_effect=[*pulls, RuntimeError("unavailable agenda")]):
        root = Path(folder)
        for relative in ("data/permits.json", "data/permit_events.json", "public/data/permits.json",
                         "public/data/sources.json"):
            (root / relative).parent.mkdir(parents=True, exist_ok=True)
            copyfile(ROOT / relative, root / relative)
        public = root / "public/data"
        for attempt in range(3):
            pipeline.run(root)
            report = verify(root, baseline)
            assert rss(root) == original_rss
            stored = load_permits(root / "data/permits.json")
            assert prior.keys() == stored.keys()
            assert (ROOT / "data/permit_events.json").read_bytes() == (root / "data/permit_events.json").read_bytes()
            source, = (row for row in json.loads((public / "sources.json").read_bytes())["sources"]
                       if row["source"] == City.name)
            assert source["issuance_status"] == "unavailable" and source["newest_permit_date"] is None
            assert source["latest_project_date"] == "2026-12-09" and source["coverage_is_partial"] is True
            if attempt == 2:
                assert source["technical_status"] == "error" and "unavailable agenda" in source["note"]
                assert source["last_success_at"] == successful and stored == accepted
            else:
                assert source["technical_status"] == "ok" and source["project_records_seen"] == 5
                successful = source["last_success_at"]
                accepted = stored
            rows = json.loads((public / "planning.json").read_bytes())["projects"]
            projects = {row["key"]: row for row in rows}
            assert len(projects) == len(rows)
            with (public / "planning.csv").open(encoding="utf8", newline="") as stream:
                exports = {row["key"]: row for row in csv.DictReader(stream)}
            for key, (day, url) in CONTROLS.items():
                row, exported = projects[key], exports[key]
                assert row["record_kind"] == exported["record_kind"] == "planning"
                assert row["activity_date"] == exported["activity_date"] == day
                assert not row["issue_date"] and not exported["issue_date"] and not exported["issued_date"]
                assert row["source_url"] == exported["source_url"] == url
                assert row["first_seen_at"] == prior[key].first_seen_at
                assert row["raw"]["open_house_evidence"]["source_url"] == prior[key].source_url
                assert row["address"] == prior[key].address and len(row["raw"]["commission_agendas"]) == 1
                assert row["work_description"] == exported["work_description"] and not row["contractor"]
            hank = projects["UT:SALT LAKE CITY:SLC-PLAN-PLNPCM2026-00649"]
            assert hank["units"] == 21 and hank["reported_party_role"] == "Owner representative"
            issued = json.loads((public / "permits.json").read_bytes())["permits"]
            slc = [row for row in issued if row["jurisdiction"] == City.name]
            assert len(slc) == 6 and max(row["issue_date"] for row in slc) == "2024-12-20"
            assert all(stored[row["key"]] == prior[row["key"]] for row in slc)
            assert CONTROLS.keys().isdisjoint(row["key"] for row in issued)
            applications = json.loads((public / "applications.json").read_bytes())["applications"]
            assert CONTROLS.keys().isdisjoint(row["key"] for row in applications)
    print(json.dumps({"controls": CONTROLS, "verified": report, "agenda_pulls": 2, "failed_pull_retained": True,
                      "new_issued": 0, "historical_city_issues": 6, "rss_sets_preserved": 5}))


if __name__ == "__main__":
    main()

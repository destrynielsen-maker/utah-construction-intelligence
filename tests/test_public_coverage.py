from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from utah_permits.coverage import normalize_source_health, write_coverage
from utah_permits.models import Permit


GENERATED_AT = "2026-12-05T21:41:20+00:00"


class PublicCoverageTests(unittest.TestCase):
    def coverage(self, health, permits=(), projects=(), current=()):
        with tempfile.TemporaryDirectory() as directory:
            data_dir = Path(directory)
            write_coverage(data_dir, health, permits, projects, set(current), GENERATED_AT)
            publication = json.loads((data_dir / "coverage.json").read_text(encoding="utf-8"))
        self.assertEqual(publication["schema_version"], 2)
        return {row["name"]: row for row in publication["jurisdictions"]}

    def test_planning_check_and_retained_history_do_not_establish_current_issuance(self):
        source = {"source": "Salt Lake City", "status": "healthy", "technical_status": "ok",
                  "freshness_status": "fresh", "project_records_seen": 1, "last_success_at": GENERATED_AT,
                  "source_url": "https://www.slc.gov/planning/public-meetings/open-houses/"}
        historical = Permit("UT", "Salt Lake City", "BLD2024-1", "2024-07-15", "New Build",
                            "456 N Main St", "Official historical layer", "https://example.test/permits", qualifies=True)
        project = Permit("UT", "Salt Lake City", "PLAN-1", "2026-12-02", "Planning",
                         "123 N Main St", "Official planning source", source["source_url"],
                         raw={"lead_stage": "PLANNING"})
        rows = self.coverage([source], [historical, project], [project])
        city = rows["Salt Lake City"]
        self.assertEqual(city["technical_status"], "ok")
        self.assertEqual(city["planning_status"], "available")
        self.assertEqual(city["planning_records"], 1)
        self.assertEqual(city["issuance_coverage"], "historical_snapshot")
        self.assertEqual(city["issuance_technical_status"], "not_configured")
        self.assertEqual(city["acquisition_status"], "export_needed")
        self.assertEqual(city["access_method"], "lookup_only")
        self.assertEqual(city["issued_records"], 1)
        self.assertEqual(city["current_count_status"], "unverified")
        self.assertIsNone(city["observed_issuance_start"])
        self.assertIn("current", city["gap"].lower())
        self.assertIn("register", city["next_step"])
        self.assertEqual(rows["Murray"]["issuance_coverage"], "source_unverified")
        self.assertEqual(rows["Murray"]["acquisition_status"], "export_needed")
        self.assertIn("address and parcel", rows["Murray"]["gap"])
        self.assertEqual(rows["South Jordan"]["issuance_coverage"], "lookup_only")
        self.assertEqual(rows["South Jordan"]["acquisition_status"], "export_needed")
        self.assertIn("cityview.southjordanutah.gov", rows["South Jordan"]["issuance_source_url"])
        for city in ("Draper", "Herriman"):
            self.assertEqual(rows[city]["acquisition_status"], "export_needed")
            self.assertEqual(rows[city]["current_count_status"], "unverified")
        self.assertIn("reuse permission", rows["Draper"]["gap"])
        self.assertIn("written permission", rows["Herriman"]["gap"])
        self.assertEqual(rows["St. George"]["current_count_status"], "unverified")
        self.assertEqual(rows["Altamont"]["issuance_coverage"], "not_researched")
        self.assertTrue(all(row["gap"] and row["next_step"] for row in rows.values()))

    def test_msd_service_area_points_to_district_without_recounting_permits(self):
        district = "Greater Salt Lake Municipal Services District"
        health = {
            "source": "Greater Salt Lake MSD Cityworks", "issuing_authority": district,
            "technical_status": "ok", "status": "healthy", "issuance_status": "ok",
            "issued_records_seen": 1, "freshness_status": "fresh", "coverage_is_partial": True,
            "coverage_scope_note": "Current Cityworks register coverage remains limited.",
        }
        permit = Permit(
            "UT", district, "TWN26-2156", "2026-11-24", "Residential Townhome",
            "3910 S Fan Mountain Ct", health["source"], "https://example.test/case", qualifies=True,
            raw={"district_service_area": "Magna"},
        )
        rows = self.coverage([health], [permit], current=[permit.key])
        self.assertEqual(rows[district]["issuance_coverage"], "partial")
        self.assertEqual(rows[district]["current_issued"], 1)
        for alias in ("Magna", "Magna City"):
            self.assertEqual(rows[alias]["canonical_issuer_id"], "UT:MAGNA")
            self.assertEqual(rows[alias]["issuance_coverage"], "district_service")
            self.assertEqual(rows[alias]["service_provider"], district)
            self.assertEqual(rows[alias]["service_area"], "Magna")
            self.assertEqual(rows[alias]["current_issued"], 0)
        self.assertIsNone(rows["Salt Lake City"]["service_provider"])

    def test_reviewed_municipal_gaps_keep_planning_separate_from_issuance(self):
        planning_url = "https://www.utah.gov/pmn/sitemap/publicbody/296.html"
        source = {"source": "Clearfield", "status": "healthy", "technical_status": "ok",
                  "project_records_seen": 1, "record_kinds": ["project_activity"], "source_url": planning_url}
        project = Permit("UT", "Clearfield", "PLAN-1", "2026-11-30", "Planning",
                         "123 N Main St", "Official planning source", planning_url,
                         raw={"lead_stage": "PLANNING"})
        rows = self.coverage([source], [project], [project])
        gaps = {
            "Clearfield": "CivicReview",
            "Clinton": "CityInspect",
            "Centerville": "annual financial report",
            "North Salt Lake": "annual total",
            "West Point": "by development",
            "South Weber": "project-specific status links",
            "Daniel": "town planner's report",
            "Levan": "council minutes",
            "Spanish Fork": "through June 2025",
            "Morgan County": "conflicting dates",
            "Nephi": "separate register",
            "Boulder": "Garfield County as the building issuer",
        }
        for name, reason in gaps.items():
            with self.subTest(name=name):
                row = rows[name]
                self.assertEqual(row["acquisition_status"], "export_needed")
                self.assertEqual(row["current_count_status"], "unverified")
                self.assertEqual(row["issued_records"], 0)
                self.assertTrue(row["issuance_source_url"].startswith("https://"))
                self.assertIn(reason, row["gap"])
        self.assertEqual(rows["Clearfield"]["planning_status"], "available")
        self.assertEqual(rows["Clearfield"]["planning_source_url"], planning_url)
        self.assertEqual(rows["Clearfield"]["planning_records"], 1)
        self.assertEqual(rows["South Weber"]["planning_status"], "not_collected")

    def test_cached_and_refreshed_health_share_fields_without_claiming_a_new_check(self):
        base = {"source": "Murray", "status": "no_data", "technical_status": "ok"}
        cached = normalize_source_health({**base, "last_attempt_at": "2026-12-04T21:00:00+00:00"}, GENERATED_AT)
        refreshed = normalize_source_health({**base, "last_attempt_at": GENERATED_AT,
                                             "issuance_status": "unavailable", "project_records_seen": 0}, GENERATED_AT)
        self.assertEqual(cached.keys(), refreshed.keys())
        self.assertEqual(cached["record_kinds"], ["project_activity"])
        self.assertEqual(cached["issuance_status"], "unavailable")
        self.assertFalse(cached["attempted_in_publication"])
        self.assertTrue(refreshed["attempted_in_publication"])
        self.assertFalse(refreshed["verified_zero_issuance"])

    def test_cache_county_service_areas_share_the_county_issuer_totals(self):
        source = {
            "source": "Cache County building permits", "issuing_authority": "Cache County",
            "technical_status": "ok", "status": "healthy", "issuance_status": "ok",
            "issued_records_seen": 1, "freshness_status": "fresh", "coverage_is_partial": True,
            "coverage_scope_note": "Published month lists, no independent totals.",
        }
        permit = Permit(
            "UT", "Cache County", "15993", "2026-11-05", "Single Dwelling",
            "290 W 550 N, Smithfield", source["source"], "https://example.test/case", qualifies=True,
            raw={"permitting_service_area": "Smithfield"},
        )
        rows = self.coverage([source], [permit], current=[permit.key])
        self.assertEqual(rows["Cache County"]["issuance_coverage"], "partial")
        self.assertEqual(rows["Cache County"]["current_issued"], 1)
        self.assertEqual(rows["Smithfield"]["issuance_coverage"], "county_service")
        self.assertEqual(rows["Smithfield"]["service_provider"], "Cache County")
        self.assertEqual(rows["Smithfield"]["service_area"], "Smithfield")
        self.assertEqual(rows["Smithfield"]["current_issued"], 0)
        self.assertIsNone(rows["Logan"]["service_provider"])
        self.assertIsNone(rows["Nibley"]["service_provider"])

    def test_zero_current_distinguishes_failed_empty_and_qualified_scope(self):
        checks = [
            {"source": "Provo", "status": "degraded", "technical_status": "error", "cached_data_available": True},
            {"source": "Ogden", "status": "no_data", "technical_status": "ok", "records_seen": 0},
            {"source": "South Salt Lake", "status": "healthy", "technical_status": "ok",
             "freshness_status": "fresh", "issued_records_seen": 10, "qualifying_records": 0},
            {"source": "Orem", "status": "no_data", "technical_status": "ok", "verified_zero_issuance": True,
             "verified_coverage_start": "2026-11-01", "verified_coverage_end": "2026-11-30"},
        ]
        rows = self.coverage(checks)
        self.assertEqual(rows["Provo"]["current_count_status"], "failed_refresh")
        self.assertEqual(rows["Ogden"]["current_count_status"], "no_collected_rows")
        self.assertEqual(rows["South Salt Lake"]["current_count_status"], "no_qualifying_rows")
        self.assertEqual(rows["Orem"]["current_count_status"], "verified_zero")
        self.assertEqual(rows["Orem"]["issuance_coverage"], "verified_collection")
        self.assertFalse(normalize_source_health({
            **checks[-1], "technical_status": "error",
        }, GENERATED_AT)["verified_zero_issuance"])

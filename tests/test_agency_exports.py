from __future__ import annotations

import json
import tempfile
import unittest
from dataclasses import replace
from datetime import date
from pathlib import Path

from openpyxl import Workbook

from utah_permits.agency_exports import read_register, merge_register
from utah_permits.pipeline import _collect_exports


class AgencyExportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.directory = self.root / "data" / "agency-exports"
        self.directory.mkdir(parents=True)
        self.config = {
            "authority": "Salt Lake City",
            "file": "permits.csv",
            "source_url": "https://www.slc.gov/buildingservices/",
            "observed_on": "2026-12-04",
            "columns": {
                "permit_number": "Permit", "issued_date": "Issued", "status": "Status",
                "address": "Site", "permit_type": "Type", "application_date": "Applied",
            },
        }
        self.day = date(2026, 12, 5)
        self.header = "Permit,Issued,Status,Site,Type,Applied\n"
        self.valid = "00012,2026-12-01,Issued,100 Main,New single family dwelling,2026-11-01\n"

    def write_register(self, rows):
        path = self.directory / self.config["file"]
        path.write_text(self.header + rows, encoding="utf-8")
        return path

    def test_exact_duplicates_and_statuses(self):
        self.write_register(self.valid * 2 +
                            "00013,,Approved,200 Main,New commercial building,2026-12-02\n"
                            "00014,2026-12-02,Approved,300 Main,New commercial building,2026-11-18\n"
                            "00015,2026-12-02,Issued,400 Main,New single family dwelling,\n"
                            "00015,2026-12-02,Issued,400 Other,New single family dwelling,\n")
        result = read_register(self.root, self.config, self.day)
        self.assertEqual([p.permit_number for p in result.permits], ["00012", "00013"])
        self.assertTrue(result.permits[0].has_issue_date)
        self.assertFalse(result.permits[1].has_issue_date)
        self.assertEqual(result.permits[1].raw["lead_stage"], "APPROVED")
        self.assertEqual(len(result.review), 2)

    def test_excel_dates_and_padded_numbers(self):
        self.config["file"] = "permits.xlsx"
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(self.header.strip().split(","))
        sheet.append([12, date(2026, 12, 1), "Issued", "100 Main", "New single family dwelling", None])
        sheet["A2"].number_format = "00000"
        workbook.save(self.directory / self.config["file"])
        permit, = read_register(self.root, self.config, self.day).permits
        self.assertEqual(permit.permit_number, "00012")
        self.assertEqual(permit.issued_date, "2026-12-01")

    def test_overlap_enriches_evidence_and_preserves_existing_identity(self):
        self.write_register(self.valid)
        row, = read_register(self.root, self.config, self.day).permits
        old = row.from_dict(row.to_dict())
        old.raw = {"date_semantics": "permit_issued_date"}
        old.first_seen_at = old.last_seen_at = "2026-12-01T20:00:00+00:00"
        old.source_url = "https://www.slc.gov/another-official-source"
        existing = {old.key: old}
        updated, review = merge_register([row], existing, "2026-12-04T00:00:00+00:00")
        self.assertFalse(review)
        result = existing[old.key]
        self.assertEqual(updated, [result])
        self.assertEqual(result.first_seen_at, old.first_seen_at)
        self.assertEqual(result.source_url, old.source_url)
        self.assertEqual(result.raw["agency_export_url"], row.source_url)
        row.address = "100 Other"
        _, review = merge_register([row], existing, "2026-12-04T00:00:00+00:00")
        self.assertEqual(len(review), 1)
        self.assertEqual(existing[old.key].address, "100 Main")

    def test_official_export_completion_updates_an_existing_live_observation(self):
        self.write_register(self.valid)
        row, = read_register(self.root, self.config, self.day).permits
        old = replace(row, raw={"date_semantics": "permit_issued_date"},
                      first_seen_at="2026-12-01T20:00:00+00:00",
                      last_seen_at="2026-12-02T20:00:00+00:00",
                      source_url="https://www.slc.gov/live-permit")
        for completion in (None, "2026-12-03"):
            with self.subTest(completion=completion):
                incoming = replace(row, status="Completed" if completion is None else "Issued",
                                   raw=row.raw | {"completion_date": completion})
                store = {old.key: old}
                accepted, review = merge_register([incoming], store, "2026-12-04T00:00:00+00:00")
                self.assertFalse(review)
                merged, = accepted
                self.assertTrue(merged.is_completed)
                self.assertEqual(merged.first_seen_at, old.first_seen_at)
                self.assertEqual(merged.permit_number, old.permit_number)
                self.assertEqual(merged.source_url, old.source_url)
                self.assertEqual(merged.raw.get("completion_date"), completion)
                evidence = merged.raw["field_evidence"]["completion_date" if completion else "status"]
                self.assertEqual(evidence["source_url"], row.source_url)
                self.assertEqual(evidence["file_sha256"], row.raw["source_file_sha256"])
                repeated, review = merge_register([incoming], store, "2026-12-04T00:00:00+00:00")
                self.assertEqual(repeated, [merged])
                self.assertFalse(review)

    def test_same_file_and_failed_pull_preserve_observation_and_history(self):
        path = self.write_register(self.valid)
        manifest = self.root / "data" / "agency-exports.json"
        manifest.write_text(json.dumps({"exports": [self.config]}), encoding="utf-8")
        stored = {}
        first, keys = next(_collect_exports(self.root, stored, {}, "2026-12-05T00:00:00+00:00", self.day))
        self.assertEqual(keys, {"UT:SALT LAKE CITY:00012"})
        self.config["observed_on"] = "2026-12-05"
        manifest.write_text(json.dumps({"exports": [self.config]}), encoding="utf-8")
        same, same_keys = next(_collect_exports(self.root, stored, {first["source"]: first},
                                                "2026-12-05T06:00:00+00:00", self.day))
        self.assertEqual(same_keys, keys)
        self.assertEqual(same["source_observed_on"], "2026-12-04")
        self.assertEqual(same["last_success_at"], first["last_success_at"])
        self.assertEqual(stored[next(iter(keys))].last_seen_at, "2026-12-04T00:00:00+00:00")
        path.unlink()
        failed, failed_keys = next(_collect_exports(self.root, stored, {same["source"]: same},
                                                    "2026-12-05T12:00:00+00:00", self.day))
        self.assertEqual(failed_keys, keys)
        self.assertEqual(failed["status"], "degraded")
        self.assertEqual(failed["issued_observation_status"], "retained")
        self.assertEqual(failed["newest_permit_date"], "2026-12-01")
        self.assertEqual(failed["last_success_at"], first["last_success_at"])
        self.assertEqual(set(stored), keys)

    def test_fresh_file_supports_the_same_permit_when_live_collection_fails(self):
        self.write_register(self.valid)
        row, = read_register(self.root, self.config, self.day).permits
        stored_permit = replace(row, permit_type="New single-family dwelling",
                                raw={"source_kind": "city_permit_archive", "date_semantics": "permit_issued_date"},
                                source_url="https://www.slc.gov/individual-permit",
                                first_seen_at="2026-12-01T20:00:00+00:00",
                                last_seen_at="2026-12-02T20:00:00+00:00")
        manifest = self.root / "data" / "agency-exports.json"
        manifest.write_text(json.dumps({"exports": [self.config]}), encoding="utf-8")
        prior = {"Salt Lake City": {"status": "error", "technical_status": "error"}}
        store = {stored_permit.key: stored_permit}
        health, keys = next(_collect_exports(self.root, store, prior, "2026-12-05T00:00:00+00:00", self.day))
        self.assertEqual(keys, {stored_permit.key})
        self.assertEqual(health["issued_observation_status"], "observed")
        merged = store[stored_permit.key]
        self.assertEqual(merged.source_url, stored_permit.source_url)
        self.assertEqual(merged.raw["agency_export_url"], row.source_url)

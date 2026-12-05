from __future__ import annotations

from dataclasses import replace
from unittest import TestCase

from utah_permits.models import Permit
from utah_permits.reconcile import alternate_permit_ids, reconcile_permit


INITIAL = "2026-12-01T21:00:00+00:00"
NEXT = "2026-12-02T21:00:00+00:00"


class ReconciliationTests(TestCase):
    def setUp(self):
        self.permit = Permit(
            "UT", "Provo", "AB-0012", "2026-12-01", "New Commercial Building", "100 Main",
            "Permit report", "https://example.gov/november", status="Issued",
            contractor="Test Company", valuation=100_000,
            first_seen_at=INITIAL, last_seen_at=INITIAL,
            raw={"date_semantics": "permit_issued_date", "contractor_role": "General Contractor",
                 "square_footage": 9000, "description": "New commercial warehouse"},
        )

    def test_direct_refresh_preserves_fields_and_their_original_evidence(self):
        current = replace(self.permit, permit_number="ab-0012", valuation=None, contractor=None,
                          source_url="https://example.gov/december",
                          raw={"date_semantics": "permit_issued_date", "description": None})
        merged, review = reconcile_permit(current, self.permit, NEXT)
        self.assertIsNone(review)
        self.assertEqual(merged.raw["description"], "New commercial warehouse")
        self.assertEqual(merged.raw["square_footage"], 9000)
        self.assertEqual(merged.valuation, 100_000)
        self.assertEqual(merged.contractor, "Test Company")
        self.assertEqual(merged.raw["contractor_role"], "General Contractor")
        self.assertEqual(merged.raw["field_evidence"]["square_footage"],
                         {"source_url": self.permit.source_url, "observed_at": INITIAL})
        self.assertEqual(merged.first_seen_at, INITIAL)
        self.assertEqual(merged.last_seen_at, NEXT)
        self.assertEqual(merged.permit_number, self.permit.permit_number)
        self.assertIsNone(current.valuation)
        self.assertNotIn("field_evidence", self.permit.raw)
        self.assertEqual(reconcile_permit(current, merged, NEXT), (merged, None))

    def test_direct_refresh_does_not_reopen_a_completed_permit(self):
        terminal = replace(self.permit, status="Completed", raw=self.permit.raw | {"completion_date": "2026-12-01"})
        later = replace(self.permit, source_url="https://example.gov/december")
        merged, review = reconcile_permit(later, terminal, NEXT)
        self.assertIsNone(review)
        self.assertTrue(merged.is_completed)
        self.assertEqual(merged.status, "Completed")
        self.assertEqual(merged.raw["completion_date"], "2026-12-01")
        self.assertEqual(merged.raw["field_evidence"]["status"]["source_url"], terminal.source_url)

    def test_issue_and_site_disagreements_are_held_for_review(self):
        for change in ({"issued_date": "2026-12-03"}, {"address": "200 Main"}):
            with self.subTest(change=change):
                merged, review = reconcile_permit(replace(self.permit, **change), self.permit, NEXT)
                self.assertIsNone(merged)
                self.assertTrue(review)
        distinct = replace(self.permit, permit_number="AB0012")
        self.assertEqual(alternate_permit_ids([self.permit, distinct]), {self.permit.key, distinct.key})

    def test_confirmed_issuance_does_not_inherit_an_application_status(self):
        application = replace(self.permit, issued_date="2026-11-30", status="Approved",
                              raw={"date_semantics": "application_recorded_date", "lead_stage": "APPROVED"})
        issued = replace(self.permit, status=None)
        merged, review = reconcile_permit(issued, application, NEXT)
        self.assertIsNone(review)
        self.assertTrue(merged.has_issue_date)
        self.assertEqual(merged.issued_date, "2026-12-01")
        self.assertIsNone(merged.status)

import unittest

from utah_permits.construction_type import collect_construction_type, normalize_construction_type
from utah_permits.models import Permit


class ConstructionTypeTests(unittest.TestCase):
    def test_normalizes_explicit_ibc_types(self):
        for value, expected in [("Type II", "Type II"), ("II-A", "Type IIA"),
                                ("type V B", "Type VB"), ("IV-HT", "Type IV-HT")]:
            with self.subTest(value=value):
                self.assertEqual(normalize_construction_type(value), expected)

    def test_declines_ambiguous_and_non_ibc_values(self):
        for value in ("Type I and Type VA", "Type IIB or V-B", "Risk Category II",
                      "wood frame", "IRC", "IIIC", "Type II construction pending"):
            with self.subTest(value=value):
                self.assertIsNone(normalize_construction_type(value))

    def test_publishes_official_field_and_preserves_work_type(self):
        permit = self.permit({"ConstructionType": "Type III-A"})
        collect_construction_type(permit)
        self.assertEqual(permit.construction_type, "Type IIIA")
        self.assertEqual(permit.construction_type_source_url, permit.source_url)
        self.assertEqual(permit.permit_type, "New Construction")

    def test_requires_explicit_label_and_agreement(self):
        permit = self.permit({"description": "Risk Category II\nIBC construction type: V-B"})
        collect_construction_type(permit)
        self.assertEqual(permit.construction_type, "Type VB")
        for raw in ({"description": "Wood frame, Occupancy Group A, Risk Category II"},
                    {"ConstructionType": "IIA", "description": "Construction Type: VB"},
                    {"description": "Existing construction type: VB"}):
            with self.subTest(raw=raw):
                record = self.permit(raw)
                collect_construction_type(record)
                self.assertIsNone(record.construction_type)
                self.assertIsNone(record.construction_type_source_url)

    @staticmethod
    def permit(raw):
        return Permit("UT", "Provo", "TEST-1", "2026-11-09", "New Construction", "100 Main St",
                      "Official permit source", "https://example.com/permit", raw=raw)

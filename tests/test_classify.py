import unittest

from utah_permits.classify import classify_permit
from utah_permits.models import Permit


def permit(jurisdiction, permit_type, building_use=None, valuation=None, units=None, contractor=None):
    return Permit(
        state="UT",
        jurisdiction=jurisdiction,
        permit_number="TEST-1",
        issued_date="2026-08-01",
        permit_type=permit_type,
        building_use=building_use,
        valuation=valuation,
        units=units,
        contractor=contractor,
        address="1 Main St",
        source_name="test",
        source_url="https://example.com",
    )


class ClassificationTests(unittest.TestCase):
    def test_orem_single_family(self):
        p = classify_permit(permit("Orem", "Single Family Dwelling", valuation=800000, contractor="Builder LLC"))
        self.assertTrue(p.qualifies)
        self.assertEqual(p.classification, "SINGLE_FAMILY")
        self.assertGreaterEqual(p.score, 25)

    def test_orem_remodel_excluded(self):
        p = classify_permit(permit("Orem", "Remodel (C)", valuation=5000000))
        self.assertFalse(p.qualifies)
        self.assertEqual(p.score, 0)

    def test_summit_multifamily(self):
        p = classify_permit(permit("Summit County", "Residential: Multi-Family (Apartments or Condominiums) (IBC)"))
        self.assertTrue(p.qualifies)
        self.assertEqual(p.classification, "MULTIFAMILY")

    def test_summit_utility_excluded(self):
        p = classify_permit(permit("Summit County", "Residential: Utility Replacement/Upgrade"))
        self.assertFalse(p.qualifies)

    def test_provo_mfr_new(self):
        p = classify_permit(permit("Provo", "New Construction - Apartments", building_use="MFR", units=120, valuation=25000000, contractor="GC LLC"))
        self.assertTrue(p.qualifies)
        self.assertEqual(p.classification, "MULTIFAMILY")
        self.assertGreaterEqual(p.score, 80)

    def test_provo_mfr_remodel_excluded(self):
        p = classify_permit(permit("Provo", "Interior Remodel", building_use="MFR"))
        self.assertFalse(p.qualifies)

    def test_provo_occupancy_labels_do_not_qualify_existing_work(self):
        for work_type, use in (
            ("Apartment Remodel", "MFR"),
            ("Addition - Single Family Dwelling", "SFR"),
            ("Duplex Alteration", "TFR"),
            ("Apartment", "MFR"),
        ):
            with self.subTest(work_type=work_type):
                result = classify_permit(permit("Provo", work_type, building_use=use))
                self.assertFalse(result.qualifies)
                self.assertEqual(result.score, 0)

    def test_provo_mixed_work_is_held_for_review(self):
        result = classify_permit(permit("Provo", "New Construction and Tenant Improvement", building_use="COM"))
        self.assertFalse(result.qualifies)
        self.assertEqual(result.new_construction_confidence, "LOW")
        self.assertIn("classification_review", result.raw)

    def test_provo_explicit_new_buildings_remain_eligible(self):
        for work_type, use, category in (
            ("New Single-Family Dwelling", "SFR", "SINGLE_FAMILY"),
            ("New Apartment Building", "MFR", "MULTIFAMILY"),
            ("New Duplex", "TFR", "MULTIFAMILY"),
            ("New Commercial Building", "COM", "COMMERCIAL"),
        ):
            with self.subTest(work_type=work_type):
                result = classify_permit(permit("Provo", work_type, building_use=use))
                self.assertTrue(result.qualifies)
                self.assertEqual(result.classification, category)


if __name__ == "__main__":
    unittest.main()

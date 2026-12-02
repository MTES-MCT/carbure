from django.db import IntegrityError, transaction
from django.test import TestCase

from traceability.models import Material
from traceability.models.material import ADEME_CHOICES


class MaterialConstraintsTest(TestCase):
    def test_accepts_each_ademe_code_and_blank(self):
        for index, value in enumerate(("", *ADEME_CHOICES)):
            with self.subTest(ademe=value):
                material = Material.objects.create(
                    code=f"ADEME-{index}", name=f"ADEME {index}", unit=Material.KG, ademe=value
                )
                material.refresh_from_db()
                self.assertEqual(material.ademe, value)

    def test_rejects_invalid_or_unprocessed_ademe_codes(self):
        for value in ("INVALID", "4A-GR / F2", "1B-PFA (V)"):
            with self.subTest(ademe=value), self.assertRaises(IntegrityError), transaction.atomic():
                Material.objects.create(code="ADEME-INVALID", name="ADEME invalide", unit=Material.KG, ademe=value)

    def test_allows_null_lhv_and_density(self):
        material = Material.objects.create(code="MAT-NULL", name="Sans facteur", unit=Material.KG)
        self.assertIsNone(material.lhv)
        self.assertIsNone(material.density)

    def test_rejects_zero_or_negative_factors(self):
        cases = (("lhv", 0), ("lhv", -1), ("density", 0), ("density", -1))
        for index, (field, value) in enumerate(cases):
            with self.subTest(field=field, value=value), self.assertRaises(IntegrityError), transaction.atomic():
                Material.objects.create(code=f"X{index}", name=f"{field} {value}", unit=Material.KG, **{field: value})

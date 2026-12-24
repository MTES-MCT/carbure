from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import SimpleTestCase, TestCase

from traceability.handlers import lookups
from traceability.models import Material


class MaterialAdemeCodeTest(SimpleTestCase):
    def test_ademe_code_choices(self):
        field = Material._meta.get_field("ademe_code")
        for value in ("1A-PFA", "3A-BFVBD", "4A-GR"):
            self.assertEqual(field.clean(value, None), value)
        self.assertIsNone(field.clean(None, None))
        with self.assertRaises(ValidationError):
            field.clean("4A-GR / C1", None)


class MaterialLookupsTest(TestCase):
    def test_material_lookup_only_returns_active_materials(self):
        active = Material.objects.create(code="ACTIVE", name="Active", unit=Material.KG)
        Material.objects.create(code="INACTIVE", name="Inactive", unit=Material.KG, is_active=False)

        self.assertEqual(list(lookups.material(None)), [active])


class MaterialConstraintsTest(TestCase):
    def test_allows_null_lhv_and_density(self):
        material = Material.objects.create(code="MAT-NULL", name="Sans facteur", unit=Material.KG)
        self.assertIsNone(material.lhv)
        self.assertIsNone(material.density)

    def test_rejects_zero_or_negative_factors(self):
        cases = (("lhv", 0), ("lhv", -1), ("density", 0), ("density", -1))
        for index, (field, value) in enumerate(cases):
            with self.subTest(field=field, value=value), self.assertRaises(IntegrityError), transaction.atomic():
                Material.objects.create(code=f"X{index}", name=f"{field} {value}", unit=Material.KG, **{field: value})

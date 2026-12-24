import os
import runpy
from contextlib import redirect_stdout
from decimal import Decimal
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.test import TestCase

from feedstocks.models import Classification
from traceability.fixtures.load_materials import load_materials
from traceability.models import Material, MaterialGhgDefault, MaterialTag, RedMaterial
from traceability.models.material_tag import Tag

IMPORT_ERRORS = (ValidationError, ValueError, IntegrityError)


class LoadMaterialsTest(TestCase):
    def setUp(self):
        self.material = Material.objects.create(code="A", name="Alpha", unit=Material.KG)
        self.other = Material.objects.create(code="B", name="Beta", unit=Material.KG)
        MaterialTag.objects.create(material=self.material, type=Tag.INDUSTRY, value="H2")
        MaterialTag.objects.create(material=self.other, type=Tag.INDUSTRY, value="H2")

    def load(self, catalog, ghg_rows=""):
        with TemporaryDirectory() as directory:
            materials_csv = Path(directory) / "materials.csv"
            materials_csv.write_text(catalog, encoding="utf-8")
            materials_csv.with_name("ghg_defaults.csv").write_text(
                "red_code,distance_min,distance_max,eec,ep,etd,eu,total\n" + ghg_rows,
                encoding="utf-8",
            )
            load_materials(materials_csv)

    def tags(self, material):
        return list(material.tags.order_by("value").values_list("type", "value"))

    def test_loads_repository_fixtures(self):
        fixtures = Path(__file__).resolve().parents[1] / "fixtures"
        with patch.dict(os.environ, {"CARBURE_HOME": str(fixtures.parents[2])}), redirect_stdout(StringIO()):
            runpy.run_path(str(fixtures / "load_materials.py"), run_name="__main__")

        red_material_ids = MaterialGhgDefault.objects.values("red_material_id")
        self.assertTrue(Material.objects.filter(is_active=True, red_material_id__in=red_material_ids).exists())
        expected_codes = {
            "BOIS-SSD": "3A-BFVBD",
            "BOIS-2910B": "3B-BFVBD",
            "BOIS-2771": "3C-BFVBD",
            "BOIS-2770": "3D-BFVBD",
            "PLQ-BOC-AGRO": "1B-PFA",
            "PLQ-VERGERS": "1B-PFA",
            "PLQ-PAYSAGE": "1C-PFA",
            "GRAN-CONNEXE-1": "4A-GR",
            "GRAN-CONNEXE-2": "4A-GR",
            "GRAN-CONNEXE-3": "4A-GR",
            "GRAN-REMANENT-1": "4A-GR",
            "GRAN-REMANENT-2": "4A-GR",
            "GRAN-REMANENT-3": "4A-GR",
            "GRAN-AGRICOLE": "4B-GR",
            "GRAN-BOIS-THERM": "4C-GR",
            "PLQ-REMANENTS": "1A-PFA",
            "ECORCES": "2A-CIB",
            "PLQ-SCIERIE": "2B-CIB",
        }
        self.assertEqual(
            dict(Material.objects.filter(ademe_code__isnull=False).values_list("code", "ademe_code")), expected_codes
        )

    def test_retires_and_reactivates_materials_without_replacing_them(self):
        self.load("code,name,unit\nA,Alpha,kg\n")
        self.other.refresh_from_db()
        self.assertFalse(self.other.is_active)

        self.load("code,name,unit\nB,Beta modifiée,kg\n")
        self.other.refresh_from_db()
        self.material.refresh_from_db()
        self.assertTrue(self.other.is_active)
        self.assertEqual(self.other.name, "Beta modifiée")
        self.assertFalse(self.material.is_active)

    def test_syncs_tags_for_listed_materials_and_clears_blank_tags(self):
        catalog = "code,name,unit,industry\nA,Alpha,kg,H2 SB H2\n"

        self.load(catalog)
        self.load(catalog)
        self.assertEqual(self.tags(self.material), [(Tag.INDUSTRY, "H2"), (Tag.INDUSTRY, "SB")])

        self.load("code,name,unit,industry\nA,Alpha,kg,\n")
        self.assertEqual(self.tags(self.material), [])
        self.assertEqual(self.tags(self.other), [(Tag.INDUSTRY, "H2")])

    def test_missing_tag_column_preserves_tags(self):
        self.load("code,name,unit\nA,Alpha,kg\n")
        self.assertEqual(self.tags(self.material), [(Tag.INDUSTRY, "H2")])

    def test_imports_and_clears_optional_fields(self):
        catalog = (
            "code,name,unit,description,category,is_waste_or_residue,ademe_code\n"
            "A,Alpha,kg,Une description,Bois, 1 ,1B-PFA\n"
            "B,Beta,kg,,,0,\n"
        )
        reset_catalogs = {
            "missing columns": "code,name,unit\nA,Alpha,kg\n",
            "blank cells": "code,name,unit,description,category,is_waste_or_residue,ademe_code\nA,Alpha,kg,,,,\n",
        }

        for case, reset_catalog in reset_catalogs.items():
            with self.subTest(case=case):
                Material.objects.filter(pk=self.other.pk).update(is_waste_or_residue=True)
                self.load(catalog)
                self.material.refresh_from_db()
                self.other.refresh_from_db()
                self.assertEqual(self.material.description, "Une description")
                self.assertEqual(self.material.classification.category, "Bois")
                self.assertEqual(self.material.ademe_code, "1B-PFA")
                self.assertIsNone(self.other.ademe_code)
                self.assertTrue(self.material.is_waste_or_residue)
                self.assertFalse(self.other.is_waste_or_residue)

                self.load(reset_catalog)
                self.material.refresh_from_db()
                self.assertEqual(self.material.description, "")
                self.assertIsNone(self.material.classification)
                self.assertIsNone(self.material.ademe_code)
                self.assertFalse(self.material.is_waste_or_residue)

    def test_reuses_category_from_the_catalog_classification(self):
        category = Classification.objects.create(group="", category="Bois", subcategory="")
        Classification.objects.create(group="Autre", category="Bois", subcategory="")

        self.load("code,name,unit,category\nA,Alpha,kg, Bois \nB,Beta,kg,Bois\n")

        self.material.refresh_from_db()
        self.other.refresh_from_db()
        self.assertEqual(self.material.classification, category)
        self.assertEqual(self.other.classification, category)

    def test_syncs_red_materials_and_ghg_defaults(self):
        self.load(
            "code,name,unit,red_code\nA,Alpha,kg,RED-A\nB,Beta,kg,RED-A\n",
            "RED-A,0,499,0,1.9,3.6,0.5,6\nRED-A,500,,0,1,2,3,6\nRED-B,0,,0,1,2,3,6\n",
        )
        self.material.refresh_from_db()
        self.other.refresh_from_db()
        self.assertEqual(self.material.red_material.code, "RED-A")
        self.assertEqual(self.material.red_material, self.other.red_material)
        self.assertCountEqual(
            MaterialGhgDefault.objects.values_list("red_material__code", "distance_min", "distance_max", "ep"),
            [("RED-A", 0, 499, Decimal("1.9")), ("RED-A", 500, None, Decimal("1")), ("RED-B", 0, None, Decimal("1"))],
        )

        self.load(
            "code,name,unit,red_code\nA,Alpha,kg,RED-C\nB,Beta,kg,\n",
            "RED-A,0,499,0,2.5,3.6,0.5,6.6\n",
        )
        self.material.refresh_from_db()
        self.other.refresh_from_db()
        self.assertEqual(self.material.red_material.code, "RED-C")
        self.assertIsNone(self.other.red_material)
        self.assertCountEqual(
            MaterialGhgDefault.objects.values_list("red_material__code", "distance_min", "ep"),
            [("RED-A", 0, Decimal("2.5"))],
        )

    def test_rejects_duplicate_ghg_ranges(self):
        ghg_rows = "RED-A,0,500,0,1,2,3,6\nRED-A,0,,0,1,2,3,6\n"
        with self.assertRaises(IMPORT_ERRORS):
            self.load("code,name,unit\nA,Alpha,kg\n", ghg_rows)

    def test_rejects_invalid_material_values(self):
        for column, value in (("industry", "INVALID"), ("is_waste_or_residue", "yes")):
            with self.subTest(column=column):
                with self.assertRaises(IMPORT_ERRORS):
                    self.load(f"code,name,unit,{column}\nA,Alpha,kg,{value}\n")

    def test_invalid_ghg_keeps_the_existing_catalog(self):
        catalog = "code,name,unit,red_code,industry\nA,Nom modifié,kg,RED-A,SB\n"
        ghg_rows = "RED-A,0,500,invalid,1,2,3,6\n"

        with self.assertRaises(IMPORT_ERRORS):
            self.load(catalog, ghg_rows)

        self.material.refresh_from_db()
        self.other.refresh_from_db()
        self.assertEqual(self.material.name, "Alpha")
        self.assertEqual(self.tags(self.material), [(Tag.INDUSTRY, "H2")])
        self.assertTrue(self.other.is_active)
        self.assertFalse(RedMaterial.objects.filter(code="RED-A").exists())

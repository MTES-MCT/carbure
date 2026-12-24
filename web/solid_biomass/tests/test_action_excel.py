from datetime import date
from decimal import Decimal
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from openpyxl import load_workbook

from core.models import Entity, Pays, StoredFile
from core.tests_utils import setup_current_user
from feedstocks.models.classification import Classification
from solid_biomass.handlers import lookups
from solid_biomass.handlers.action import SolidBiomassActionHandler
from solid_biomass.serializers.action_excel_import import SolidBiomassActionExcelImportSerializer
from solid_biomass.serializers.material_reference import MaterialReferenceSerializer
from solid_biomass.services.emissions import EMISSION_FIELDS
from traceability.factories import MaterialFactory
from traceability.models import Action, ActionStatus, Industry, MaterialGhgDefault, RedMaterial, Tag
from traceability.tests.excel import fill_action_template


class SolidBiomassActionLookupsTest(TestCase):
    def test_only_active_solid_biomass_materials_are_available(self):
        wood = MaterialFactory(tags=[(Tag.INDUSTRY, Industry.SOLID_BIOMASS)])
        MaterialFactory(tags=[(Tag.INDUSTRY, Industry.H2)])
        MaterialFactory(is_active=False, tags=[(Tag.INDUSTRY, Industry.SOLID_BIOMASS)])
        MaterialFactory()

        self.assertEqual(list(lookups.material(None)), [wood])

    def test_supply_countries_are_sorted_by_name(self):
        france = Pays.objects.create(code_pays="FR", name="France", name_en="France")
        germany = Pays.objects.create(code_pays="DE", name="Allemagne", name_en="Germany")

        self.assertEqual(list(lookups.supply_country(None)), [germany, france])


class SolidBiomassActionExcelSerializerTest(SimpleTestCase):
    def setUp(self):
        self.default = SimpleNamespace(
            distance_min=1,
            distance_max=500,
            eec=Decimal("1.1"),
            ep=Decimal("0.4"),
            etd=Decimal("3.6"),
            eu=Decimal("0.5"),
        )
        self.defaults = [self.default]
        self.material = SimpleNamespace(
            name="Plaquettes forestières",
            red_material=SimpleNamespace(ghg_defaults=Mock(all=Mock(return_value=self.defaults))),
        )
        self.country = SimpleNamespace(name="France")
        self.context = {
            "handler": SimpleNamespace(
                lookups=SimpleNamespace(
                    material=Mock(return_value=[self.material]),
                    supply_country=Mock(return_value=[self.country]),
                )
            )
        }
        self.row = {
            "material": self.material.name,
            "quantity": "12.345678",
            "delivery_year": 2026,
            "supply_country": self.country.name,
            "shipping_distance": "1 - 500 km",
            "use_default_emissions": "Non",
            **dict.fromkeys(EMISSION_FIELDS, 0),
        }

    def serialize(self, **overrides):
        serializer = SolidBiomassActionExcelImportSerializer(data={**self.row, **overrides}, context=self.context)
        serializer.is_valid(raise_exception=True)
        return serializer.validated_data

    def test_converts_tonnes_to_kilograms_and_year_to_reference_date(self):
        attrs = self.serialize()

        self.assertEqual(attrs["quantity"], Decimal("12345.678"))
        self.assertEqual(attrs["working_date"], date(2026, 12, 31))
        self.assertEqual(attrs["type"], Action.CONSUME)
        self.assertEqual(attrs["material"], self.material)
        self.assertEqual(attrs["supply_country"], self.country)
        self.assertNotIn("delivery_year", attrs)
        self.assertNotIn("pos_id", attrs)

    def test_converted_quantity_fits_model_precision(self):
        self.assertEqual(self.serialize(quantity="9999999.999999")["quantity"], Decimal("9999999999.999"))

    def test_rejects_invalid_values(self):
        for field, value in (
            ("material", "Hydrogène"),
            ("supply_country", "Pays inconnu"),
            ("quantity", "10000000"),
            ("quantity", 0),
            ("quantity", "0.0000009"),
            ("delivery_year", "2026-01-01"),
            ("shipping_distance", -1),
            ("eec", -1),
        ):
            with self.subTest(field=field, value=value):
                serializer = SolidBiomassActionExcelImportSerializer(data={**self.row, field: value}, context=self.context)
                self.assertFalse(serializer.is_valid())
                self.assertIn(field, serializer.errors)

    def test_zero_emissions_are_valid_and_excel_noise_is_truncated(self):
        attrs = self.serialize(etd=15.339000000000002)

        self.assertIs(attrs["use_default_emissions"], False)
        self.assertEqual(attrs["eec"], Decimal("0"))
        self.assertEqual(attrs["ep"], Decimal("0"))
        self.assertEqual(attrs["etd"], Decimal("15.3390000000"))

    def test_yes_fills_empty_emissions_with_default_values(self):
        attrs = self.serialize(use_default_emissions="Oui", **dict.fromkeys(EMISSION_FIELDS))

        self.assertIs(attrs["use_default_emissions"], True)
        for field in ("eec", "ep", "etd", "eu"):
            self.assertEqual(attrs[field], getattr(self.default, field))
        for field in ("el", "ei", "esca", "eccs", "eccr"):
            self.assertEqual(attrs[field], Decimal("0"))

    def test_selected_range_unpacks_both_bounds_and_selects_default_emissions(self):
        for minimum, maximum, choice in (
            (1, 500, "1 - 500 km"),
            (500, 2500, "500 - 2500 km"),
            (2500, 10000, "2500 - 10000 km"),
            (10000, None, "> 10000 km"),
        ):
            with self.subTest(choice=choice):
                self.default.distance_min = minimum
                self.default.distance_max = maximum
                attrs = self.serialize(
                    use_default_emissions="Oui",
                    shipping_distance=choice,
                    **dict.fromkeys(EMISSION_FIELDS),
                )
                self.assertEqual(attrs["shipping_distance_min"], minimum)
                self.assertEqual(attrs["shipping_distance_max"], maximum)
                self.assertEqual(attrs["etd"], self.default.etd)

    def test_distance_is_required_and_rejects_unlisted_values(self):
        for value in (None, "", 320, "0", "1-499", "10001+"):
            with self.subTest(value=value):
                serializer = SolidBiomassActionExcelImportSerializer(
                    data={**self.row, "shipping_distance": value}, context=self.context
                )
                self.assertFalse(serializer.is_valid())
                self.assertIn("shipping_distance", serializer.errors)
        data = self.row.copy()
        data.pop("shipping_distance")
        serializer = SolidBiomassActionExcelImportSerializer(data=data, context=self.context)
        self.assertFalse(serializer.is_valid())
        self.assertIn("shipping_distance", serializer.errors)

    def test_emissions_choice_accepts_boolean_values(self):
        for value in (True, False):
            with self.subTest(value=value):
                emissions = dict.fromkeys(EMISSION_FIELDS) if value else {}
                attrs = self.serialize(use_default_emissions=value, **emissions)
                self.assertIs(attrs["use_default_emissions"], value)

    def test_yes_rejects_each_emission_including_zero(self):
        for field in EMISSION_FIELDS:
            for value in (0, 12.5):
                with self.subTest(field=field, value=value):
                    serializer = SolidBiomassActionExcelImportSerializer(
                        data={
                            **self.row,
                            **dict.fromkeys(EMISSION_FIELDS),
                            "use_default_emissions": "Oui",
                            field: value,
                        },
                        context=self.context,
                    )
                    self.assertFalse(serializer.is_valid())
                    self.assertIn(field, serializer.errors)

    def test_no_requires_all_emissions(self):
        for field in EMISSION_FIELDS:
            for missing in (True, False):
                with self.subTest(field=field, missing=missing):
                    data = {**self.row, field: None}
                    if missing:
                        data.pop(field)
                    serializer = SolidBiomassActionExcelImportSerializer(data=data, context=self.context)
                    self.assertFalse(serializer.is_valid())
                    self.assertIn(field, serializer.errors)

    def test_emissions_choice_is_required_and_only_accepts_yes_or_no(self):
        for value in (None, "", "Peut-être"):
            with self.subTest(value=value):
                serializer = SolidBiomassActionExcelImportSerializer(
                    data={**self.row, "use_default_emissions": value}, context=self.context
                )
                self.assertFalse(serializer.is_valid())
                self.assertIn("use_default_emissions", serializer.errors)


class SolidBiomassActionExcelViewTest(TestCase):
    fixtures = ["json/countries.json"]

    def setUp(self):
        self.entity = Entity.objects.create(name="Chaufferie", entity_type=Entity.SOLID_BIOMASS_ENERGY_PRODUCER)
        setup_current_user(self, "biomass@carbure.local", "Tester", "password", [(self.entity, "RW")])
        self.query = {"entity_id": self.entity.pk, "industry": Industry.SOLID_BIOMASS}
        self.material = MaterialFactory(name="Plaquettes forestières", tags=[(Tag.INDUSTRY, Industry.SOLID_BIOMASS)])
        self.red_material = RedMaterial.objects.create(code="Plaquettes forestières")
        self.material.red_material = self.red_material
        self.material.save()
        self.default_values = {
            "eec": Decimal("1.1"),
            "ep": Decimal("0.4"),
            "etd": Decimal("3.6"),
            "eu": Decimal("0.5"),
        }
        self.default = MaterialGhgDefault.objects.create(
            red_material=self.red_material,
            distance_min=1,
            distance_max=500,
            **self.default_values,
            total=Decimal("5.6"),
        )
        self.row = {
            "material": self.material.name,
            "quantity": Decimal("12.345678"),
            "delivery_year": 2026,
            "supply_country": "France",
            "shipping_distance": "1 - 500 km",
            "use_default_emissions": "Non",
            **dict.fromkeys(EMISSION_FIELDS, 0),
            "etd": Decimal("15.339"),
        }

    def post_import(self, **overrides):
        buffer = fill_action_template(SolidBiomassActionHandler(), {**self.row, **overrides})
        uploaded = SimpleUploadedFile(
            "biomasse.xlsx",
            buffer.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        return self.client.post(
            reverse("traceability-action-import-actions"),
            {"file": uploaded},
            query_params=self.query,
        )

    def test_download_has_the_requested_headers_hints_and_dropdowns(self):
        self.material.classification = Classification.objects.create(category="Biomasse forestière")
        self.material.description = "Bois forestier"
        self.material.ademe_code = "1A-PFA"
        self.material.is_waste_or_residue = True
        self.material.save()
        MaterialFactory(name="Hydrogène", tags=[(Tag.INDUSTRY, Industry.H2)])
        MaterialFactory(name="Bois inactif", is_active=False, tags=[(Tag.INDUSTRY, Industry.SOLID_BIOMASS)])
        response = self.client.get(reverse("traceability-action-download-import-template"), self.query)

        self.assertEqual(response.status_code, 200)
        workbook = load_workbook(BytesIO(response.content))
        self.addCleanup(workbook.close)
        sheet = workbook["Lots de biomasse solide"]
        self.assertEqual(
            [cell.value for cell in sheet[1]],
            [
                "Combustible",
                "Quantité livrée (tonnes)",
                "Année de livraison",
                "Pays d'approvisionnement",
                "Distance parcourue (km)",
                "Utiliser les valeurs d'émission de GES",
                "EEC",
                "EL",
                "EP",
                "ETD",
                "EU",
                "ESCA",
                "ECCS",
                "ECCR",
            ],
        )
        self.assertEqual(
            [cell.value for cell in sheet[2]],
            [
                "Référentiel",
                "Cumulé sur une année pour une durabilité équivalente par combustible",
                None,
                "Liste des pays à choisir",
                "Liste de choix",
                "Oui / non",
                "gCO₂eq/MJ, valeur supérieure ou égale à 0.",
                "gCO₂eq/MJ, valeur supérieure ou égale à 0.",
                "gCO₂eq/MJ, valeur supérieure ou égale à 0.",
                "Transport et distribution",
                "gCO₂eq/MJ, valeur supérieure ou égale à 0.",
                "gCO₂eq/MJ, valeur supérieure ou égale à 0.",
                "gCO₂eq/MJ, valeur supérieure ou égale à 0.",
                "gCO₂eq/MJ, valeur supérieure ou égale à 0.",
            ],
        )
        references = workbook["References"]
        self.assertEqual(references["A2"].value, self.material.name)
        self.assertIsNone(references["A3"].value)
        self.assertIn("France", [cell.value for cell in references["D"]])
        self.assertEqual(
            [references[f"E{row}"].value for row in range(2, 6)],
            ["1 - 500 km", "500 - 2500 km", "2500 - 10000 km", "> 10000 km"],
        )
        self.assertTrue(any("E3" in validation for validation in sheet.data_validations.dataValidation))
        self.assertEqual([references["F2"].value, references["F3"].value], ["Oui", "Non"])

        fuels = workbook["Combustibles"]
        self.assertEqual(fuels.sheet_state, "visible")
        self.assertEqual(
            [cell.value for cell in fuels[1]],
            [
                "Nom",
                "Référentiel ADEM",
                "Catégorie",
                "Description",
                "Référentiel RED",
                "Déchet ou résidu",
                "Valeur GES par défaut ?",
            ],
        )
        self.assertEqual(
            list(fuels.values)[1:],
            [(self.material.name, "1A-PFA", "Biomasse forestière", "Bois forestier", self.red_material.code, "Oui", "Oui")],
        )
        self.assertEqual(fuels["A1"].alignment.indent, sheet["A1"].alignment.indent)
        self.assertEqual(fuels["A1"].font.bold, sheet["A1"].font.bold)
        self.assertAlmostEqual(fuels.column_dimensions["D"].width, 80.7109375)
        self.assertAlmostEqual(fuels.column_dimensions["E"].width, 50.7109375)

    def test_material_reference_identifies_available_ghg_defaults(self):
        no_defaults = RedMaterial.objects.create(code="Sans valeurs GES")
        material_without_defaults = MaterialFactory(
            name="Sans valeurs GES", red_material=no_defaults, tags=[(Tag.INDUSTRY, Industry.SOLID_BIOMASS)]
        )
        material_without_red = MaterialFactory(
            name="Sans matière RED", red_material=None, tags=[(Tag.INDUSTRY, Industry.SOLID_BIOMASS)]
        )
        rows = MaterialReferenceSerializer(MaterialReferenceSerializer.Meta.source, many=True).data
        values = {row["name"]: row["has_ghg_defaults"] for row in rows}
        self.assertIs(values[self.material.name], True)
        self.assertIs(values[material_without_defaults.name], False)
        self.assertIs(values[material_without_red.name], False)

        response = self.client.get(reverse("traceability-action-download-import-template"), self.query)
        self.assertEqual(response.status_code, 200)
        workbook = load_workbook(BytesIO(response.content))
        self.addCleanup(workbook.close)
        rows = list(workbook["Combustibles"].values)[1:]
        self.assertIsNone(next(row[1] for row in rows if row[0] == material_without_red.name))
        values = {row[0]: row[6] for row in rows}
        self.assertEqual(values[self.material.name], "Oui")
        self.assertEqual(values[material_without_defaults.name], "Non")
        self.assertEqual(values[material_without_red.name], "Non")

    def test_download_includes_ghg_default_reference_values(self):
        other_red_material = RedMaterial.objects.create(code="Autre combustible RED")
        MaterialGhgDefault.objects.create(
            red_material=other_red_material,
            distance_min=10000,
            distance_max=None,
            **self.default_values,
            total=Decimal("5.6"),
        )
        response = self.client.get(reverse("traceability-action-download-import-template"), self.query)

        self.assertEqual(response.status_code, 200)
        workbook = load_workbook(BytesIO(response.content))
        self.addCleanup(workbook.close)
        sheet = workbook["Valeurs GES par défaut"]
        self.assertEqual(sheet.sheet_state, "visible")
        self.assertEqual(
            [cell.value for cell in sheet[1]],
            [
                "Combustible",
                "Distance de transport",
                "eec (gCO₂eq/MJ)",
                "ep (gCO₂eq/MJ)",
                "etd (gCO₂eq/MJ)",
                "eu, hors CO₂ (gCO₂eq/MJ)",
                "Total (gCO₂eq/MJ)",
            ],
        )
        self.assertEqual(
            list(sheet.values)[1:],
            [
                (other_red_material.code, "> 10000 km", 1.1, 0.4, 3.6, 0.5, 5.6),
                (self.red_material.code, "1 - 500 km", 1.1, 0.4, 3.6, 0.5, 5.6),
            ],
        )
        self.assertEqual(sheet["C2"].data_type, "n")

    def test_import_stores_consumptions_in_kilograms_without_pos_ids(self):
        for _ in range(2):
            response = self.post_import()
            self.assertEqual(response.status_code, 201, response.content)
            self.assertEqual(response.json(), {"rows_imported": 1})

        self.assertEqual(Action.objects.count(), 2)
        self.assertEqual(StoredFile.objects.count(), 2)
        self.assertEqual(Action.objects.values("carbure_id").distinct().count(), 2)
        for action in Action.objects.all():
            self.assertEqual(action.industry, Industry.SOLID_BIOMASS)
            self.assertEqual(action.type, Action.CONSUME)
            self.assertEqual(action.status, ActionStatus.PENDING)
            self.assertEqual(action.holder, self.entity)
            self.assertEqual(action.quantity, Decimal("12345.678"))
            self.assertEqual(action.working_date, date(2026, 12, 31))
            self.assertEqual(action.supply_country.code_pays, "FR")
            self.assertEqual(action.shipping_distance_min, 1)
            self.assertEqual(action.shipping_distance_max, 500)
            self.assertEqual(action.etd, Decimal("15.339"))
            self.assertIsNone(action.pos_id)
            self.assertEqual(action.file.name, "biomasse.xlsx")

    def test_import_stores_default_emissions_and_keeps_them_when_defaults_change(self):
        response = self.post_import(use_default_emissions="Oui", **dict.fromkeys(EMISSION_FIELDS))

        self.assertEqual(response.status_code, 201, response.content)
        action = Action.objects.get()
        self.default.etd = Decimal("10")
        self.default.save()
        self.default.delete()
        action.refresh_from_db()
        for field in ("eec", "ep", "etd", "eu"):
            self.assertEqual(getattr(action, field), self.default_values[field])
        for field in ("el", "ei", "esca", "eccs", "eccr"):
            self.assertEqual(getattr(action, field), Decimal("0"))

    def assert_default_import_error(self, field, message):
        response = self.post_import(use_default_emissions="Oui", **dict.fromkeys(EMISSION_FIELDS))

        self.assertEqual(response.status_code, 400, response.content)
        errors = response.json()["validation_errors"]
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0]["row"], 3)
        self.assertEqual(errors[0]["errors"], {field: [message]})
        self.assertEqual(Action.objects.count(), 0)
        self.assertEqual(StoredFile.objects.count(), 0)

    def test_default_import_rejects_material_without_red_material(self):
        self.material.red_material = None
        self.material.save()

        self.assert_default_import_error(
            "material", "Aucune valeur d'émission de GES par défaut n'est disponible pour ce combustible."
        )

    def test_default_import_rejects_material_without_defaults(self):
        self.default.delete()

        self.assert_default_import_error(
            "material", "Aucune valeur d'émission de GES par défaut n'est disponible pour ce combustible."
        )

    def test_default_import_rejects_distance_without_matching_range(self):
        self.default.distance_max = 300
        self.default.save()

        self.assert_default_import_error(
            "shipping_distance", "Aucune valeur d'émission de GES par défaut ne couvre la distance parcourue."
        )

    def test_default_import_selects_exact_range_despite_overlapping_defaults(self):
        MaterialGhgDefault.objects.create(
            red_material=self.red_material,
            distance_min=100,
            distance_max=1000,
            **{**self.default_values, "etd": Decimal("99")},
            total=Decimal("101"),
        )

        response = self.post_import(use_default_emissions="Oui", **dict.fromkeys(EMISSION_FIELDS))

        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(Action.objects.get().etd, self.default_values["etd"])

    def test_import_stores_open_ended_distance_range(self):
        self.default.distance_min = 10000
        self.default.distance_max = None
        self.default.save()

        response = self.post_import(
            shipping_distance="> 10000 km", use_default_emissions="Oui", **dict.fromkeys(EMISSION_FIELDS)
        )

        self.assertEqual(response.status_code, 201, response.content)
        action = Action.objects.get()
        self.assertEqual(action.shipping_distance_min, 10000)
        self.assertIsNone(action.shipping_distance_max)
        self.assertEqual(action.etd, self.default_values["etd"])

    def test_import_reports_emission_errors_on_the_excel_row_and_saves_nothing(self):
        for overrides, expected in (
            ({"use_default_emissions": "Oui"}, set(EMISSION_FIELDS)),
            ({"use_default_emissions": "Non", **dict.fromkeys(EMISSION_FIELDS)}, set(EMISSION_FIELDS)),
            ({"material": "Inconnu"}, {"material"}),
            ({"supply_country": "Inconnu"}, {"supply_country"}),
        ):
            with self.subTest(overrides=overrides):
                response = self.post_import(**overrides)
                self.assertEqual(response.status_code, 400, response.content)
                errors = response.json()["validation_errors"]
                self.assertEqual(len(errors), 1)
                self.assertEqual(errors[0]["row"], 3)
                self.assertEqual(set(errors[0]["errors"]), expected)
                self.assertEqual(Action.objects.count(), 0)
                self.assertEqual(StoredFile.objects.count(), 0)

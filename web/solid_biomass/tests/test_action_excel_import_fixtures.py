from datetime import date
from decimal import Decimal
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework.test import APITestCase

from core.models import Entity, StoredFile
from core.tests_utils import setup_current_user
from solid_biomass.factories import EnergyInstallationFactory
from traceability.factories import MaterialFactory
from traceability.models import Action, ActionStatus, Industry, MaterialGhgDefault, RedMaterial, Tag

FIXTURES_DIR = Path(__file__).with_name("fixtures")


class SolidBiomassActionExcelImportFixtureTest(APITestCase):
    fixtures = ["json/countries.json"]

    def setUp(self):
        self.entity = Entity.objects.create(name="Chaufferie", entity_type=Entity.SOLID_BIOMASS_ENERGY_PRODUCER)
        self.installation = EnergyInstallationFactory(producer=self.entity)
        setup_current_user(self, "biomass@carbure.local", "Tester", "password", [(self.entity, "RW")])
        self.wood = self.create_material("WOOD", "Plaquettes forestières issues de rémanents")
        self.pellets = self.create_material("PELLETS", "Granulés de bois connexes de procédés (type 1)")
        for material, eec, transport in (
            (self.wood, "1.1", ("3.6", "7.2", "12.4", "20.8")),
            (self.pellets, "2.1", ("4.6", "8.2", "13.4", "21.8")),
        ):
            for bounds, etd in zip(((1, 500), (500, 2500), (2500, 10000), (10000, None)), transport):
                self.create_default(material, *bounds, eec=eec, etd=etd)

        self.create_material("BARK", "Écorces", with_red_material=False)
        self.create_material("SLUDGE", "Boue papetière")  # No default emissions.
        waste_wood = self.create_material("WASTE", "Bois sorti du statut de déchet")
        self.create_default(waste_wood, 500, 2500)  # No defaults for the fixture's 1-500 range.
        self.create_material("INACTIVE", "Bois inactif", is_active=False)
        MaterialFactory(code="H2", name="Hydrogène", tags=[(Tag.INDUSTRY, Industry.H2)])

    def create_material(self, code, name, *, with_red_material=True, **kwargs):
        return MaterialFactory(
            code=code,
            name=name,
            red_material=RedMaterial.objects.create(code=code) if with_red_material else None,
            tags=[(Tag.INDUSTRY, Industry.SOLID_BIOMASS)],
            **kwargs,
        )

    def create_default(self, material, minimum, maximum, *, eec="1.1", etd="3.6"):
        values = {"eec": Decimal(eec), "ep": Decimal("0.4"), "etd": Decimal(etd), "eu": Decimal("0.5")}
        MaterialGhgDefault.objects.create(
            red_material=material.red_material,
            distance_min=minimum,
            distance_max=maximum,
            **values,
            total=sum(values.values()),
        )

    def import_fixture(self, filename):
        uploaded = SimpleUploadedFile(
            filename,
            (FIXTURES_DIR / filename).read_bytes(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        return self.client.post(
            reverse("traceability-action-import-actions"),
            {"file": uploaded},
            query_params={"entity_id": self.entity.pk, "industry": Industry.SOLID_BIOMASS},
            format="multipart",
        )

    def test_import_valid_fixture_creates_eight_consumptions_with_expected_values(self):
        response = self.import_fixture("lots_biomasse_solide_valides.xlsx")

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data, {"rows_imported": 8})
        actions = list(Action.objects.order_by("pk"))
        self.assertEqual(len(actions), 8)
        self.assertEqual(ActionStatus.objects.count(), 8)
        self.assertEqual(len({action.carbure_id for action in actions}), 8)
        stored_file = StoredFile.objects.get(entity=self.entity)
        self.assertEqual(stored_file.name, "lots_biomasse_solide_valides.xlsx")
        self.assertTrue(stored_file.url)
        # Quantity in kg, year, country, distance bounds, then all eight emission columns.
        expected = [
            (self.wood, "250000", 2026, "FR", 1, 500, ("1.1", "0", "0.4", "3.6", "0.5", "0", "0", "0")),
            (self.wood, "125125", 2025, "DE", 500, 2500, ("1.1", "0", "0.4", "7.2", "0.5", "0", "0", "0")),
            (self.pellets, "0.001", 2026, "ES", 2500, 10000, ("2.1", "0", "0.4", "13.4", "0.5", "0", "0", "0")),
            (self.pellets, "500000", 2024, "FR", 10000, None, ("2.1", "0", "0.4", "21.8", "0.5", "0", "0", "0")),
            (self.wood, "12345.678", 2026, "FR", 1, 500, ("1.1", "0.2", "0.4", "15.339", "0.5", "0.6", "0.7", "0.8")),
            (self.pellets, "9999999999.999", 2026, "DE", 10000, None, ("0",) * 8),
            (self.wood, "1000", 2026, "ES", 500, 2500, ("0.1234567891", "0", "0", "0.0000000001", "0", "0", "0", "0")),
            (self.wood, "250000", 2026, "FR", 1, 500, ("1.1", "0", "0.4", "3.6", "0.5", "0", "0", "0")),
        ]
        for row, (action, values) in enumerate(zip(actions, expected), start=3):
            material, quantity, year, country, minimum, maximum, emissions = values
            with self.subTest(row=row):
                self.assertEqual(action.type, Action.CONSUME)
                self.assertEqual(action.status, ActionStatus.PENDING)
                self.assertEqual(action.industry, Industry.SOLID_BIOMASS)
                self.assertEqual(action.holder, self.entity)
                self.assertEqual(action.site, self.installation.site_ptr)
                self.assertEqual(action.material, material)
                self.assertEqual(action.quantity, Decimal(quantity))
                self.assertEqual(action.working_date, date(year, 12, 31))
                self.assertEqual(action.supply_country.code_pays, country)
                self.assertEqual(action.shipping_distance_min, minimum)
                self.assertEqual(action.shipping_distance_max, maximum)
                self.assertIsNone(action.pos_id)
                self.assertEqual(action.file, stored_file)
                self.assertEqual(action.ei, Decimal("0"))
                for field, value in zip(("eec", "el", "ep", "etd", "eu", "esca", "eccs", "eccr"), emissions):
                    self.assertEqual(getattr(action, field), Decimal(value), field)

    def test_import_invalid_fixture_reports_each_error_without_creating_actions(self):
        response = self.import_fixture("lots_biomasse_solide_avec_erreurs.xlsx")

        self.assertEqual(response.status_code, 400, response.data)
        self.assertFalse(Action.objects.exists())
        self.assertFalse(ActionStatus.objects.exists())
        self.assertFalse(StoredFile.objects.filter(entity=self.entity).exists())
        expected_fields = (
            ["material"] * 4
            + ["quantity"] * 6
            + ["delivery_year"] * 5
            + ["supply_country"] * 2
            + ["shipping_distance"] * 5
            + ["use_default_emissions"] * 2
            + ["eec", "el", "ep", "etd", "eu", "esca", "eccs", "eccr"] * 3
            + ["material", "material", "shipping_distance"]
        )
        self.assertEqual(response.data["total_errors"], 51)
        self.assertEqual(response.data["total_rows_processed"], 52)
        errors = response.data["validation_errors"]
        self.assertEqual(len(errors), 51)
        self.assertEqual([error["row"] for error in errors], list(range(3, 54)))
        for error, field in zip(errors, expected_fields):
            with self.subTest(row=error["row"], field=field):
                self.assertEqual(set(error["errors"]), {field})
                self.assertTrue(error["errors"][field])

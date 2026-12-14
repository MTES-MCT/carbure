from datetime import date
from io import BytesIO
from unittest.mock import patch

import openpyxl
from django.test import SimpleTestCase, TestCase
from rest_framework.exceptions import ValidationError

from core.models import Entity, UserRights
from core.tests_utils import PermissionTestMixin, setup_current_user
from tiruert.models import FossilFuel, FossilFuelCategory, MacFossilFuel
from tiruert.permissions import HasTiruertRightsObjectives, HasTiruertWriteRights
from tiruert.services.mac_fossil_fuel import validate_density
from tiruert.views import MacFossilFuelViewSet


class MacFossilFuelExportEndpointSecurityTest(TestCase):
    def setUp(self):
        super().setUp()
        self.url = "/api/tiruert/mac-fossil-fuel/export/"

        self.allowed_entity = Entity.objects.create(
            name="Operateur autorise test",
            entity_type=Entity.OPERATOR,
            is_tiruert_liable=True,
            accise_number="ACC-ALLOWED",
            has_mac=False,
        )
        self.other_entity = Entity.objects.create(
            name="Operateur autre societe test",
            entity_type=Entity.OPERATOR,
            is_tiruert_liable=True,
            accise_number="ACC-OTHER",
            has_mac=False,
        )

        category = FossilFuelCategory.objects.create(name="Essence")
        self.fuel = FossilFuel.objects.create(
            label="SP95",
            nomenclature="SP95",
            fuel_category=category,
            pci_litre=32.0,
            masse_volumique=0.75,
            iricc_liable=True,
        )

        MacFossilFuel.objects.create(
            fuel=self.fuel,
            operator=self.allowed_entity,
            volume=100.0,
            period=1,
            year=2023,
            start_date=date(2023, 1, 1),
            end_date=date(2023, 1, 31),
        )
        MacFossilFuel.objects.create(
            fuel=self.fuel,
            operator=self.other_entity,
            volume=200.0,
            unit="kg",
            period=1,
            year=2023,
            start_date=date(2023, 1, 1),
            end_date=date(2023, 1, 31),
        )

        setup_current_user(
            self,
            "tiruert-user@carbure.local",
            "Tiruert User",
            "secret",
            [(self.allowed_entity, UserRights.ADMIN)],
        )

    def test_anonymous_user_cannot_export_mac_fossil_fuel(self):
        self.client.logout()

        response = self.client.get(self.url, {"entity_id": self.allowed_entity.id})

        self.assertEqual(response.status_code, 403)

    def test_authenticated_user_cannot_export_mac_from_other_entity(self):
        response = self.client.get(self.url, {"entity_id": self.other_entity.id})

        self.assertEqual(response.status_code, 403)

    def test_authenticated_user_can_export_own_entity_macs(self):
        MacFossilFuel.objects.create(
            fuel=self.fuel,
            operator=self.allowed_entity,
            volume=50.0,
            period=2,
            year=2023,
            start_date=date(2023, 2, 1),
            end_date=date(2023, 2, 28),
        )

        response = self.client.get(self.url, {"entity_id": self.allowed_entity.id, "year": 2023})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response["Content-Type"],
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

        workbook = openpyxl.load_workbook(BytesIO(response.content))
        sheet = workbook.active

        # Header + 1 ligne de MAC agrégée pour l'entité autorisée
        self.assertEqual(sheet.max_row, 2)
        self.assertEqual(sheet.cell(row=2, column=2).value, self.allowed_entity.name)
        self.assertEqual(sheet.cell(row=2, column=4).value, 150.0)
        self.assertEqual(sheet.cell(row=2, column=5).value, 2023)

    def test_authenticated_user_can_list_own_entity_macs(self):
        response = self.client.get("/api/tiruert/mac-fossil-fuel/", {"entity_id": self.allowed_entity.id, "year": 2023})

        self.assertEqual(response.status_code, 200)
        results = response.json()["results"]
        self.assertEqual(results, [{"fuel": "SP95", "volume": 100.0, "period": 1, "year": 2023}])

    @patch("tiruert.views.mac_fossil_fuel.mixins.replace.DeclarationPeriodService.get_current_declaration_year")
    def test_authenticated_user_can_replace_own_entity_macs(self, get_current_declaration_year):
        get_current_declaration_year.return_value = 2023

        response = self.client.put(
            "/api/tiruert/mac-fossil-fuel/replace/",
            data=[
                {"fuel": "SP95", "month": 1, "volume": 300.0},
                {"fuel": "SP95", "month": 2, "volume": 400.0},
            ],
            content_type="application/json",
            QUERY_STRING=f"entity_id={self.allowed_entity.id}&year=2023",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            set(response.json()[0]),
            {"id", "fuel", "operator", "volume", "period", "year", "depot", "start_date", "end_date"},
        )
        self.assertEqual(MacFossilFuel.objects.filter(operator=self.allowed_entity, year=2023).count(), 2)
        self.assertTrue(MacFossilFuel.objects.filter(operator=self.other_entity, year=2023, volume=200.0).exists())
        self.assertEqual(
            list(
                MacFossilFuel.objects.filter(operator=self.allowed_entity, year=2023)
                .order_by("period")
                .values_list("period", "volume")
            ),
            [(202301, 300.0), (202302, 400.0)],
        )

    @patch("tiruert.views.mac_fossil_fuel.mixins.replace.DeclarationPeriodService.get_current_declaration_year")
    def test_authenticated_user_cannot_replace_macs_for_years_before_current_declaration_year(
        self, get_current_declaration_year
    ):
        get_current_declaration_year.return_value = 2024

        response = self.client.put(
            "/api/tiruert/mac-fossil-fuel/replace/",
            data=[
                {"fuel": "SP95", "month": 1, "volume": 300.0},
            ],
            content_type="application/json",
            QUERY_STRING=f"entity_id={self.allowed_entity.id}&year=2023",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json(),
            {"year": "MACs can only be modified for the currently active declaration year onward"},
        )
        self.assertTrue(MacFossilFuel.objects.filter(operator=self.allowed_entity, year=2023, volume=100.0).exists())

    @patch("tiruert.views.mac_fossil_fuel.mixins.replace.DeclarationPeriodService.get_current_declaration_year")
    def test_replace_eligible_kg_mac_preserves_existing_replace_behavior(self, get_current_declaration_year):
        """Replacing eligible kg records still rewrites them as litres."""
        get_current_declaration_year.return_value = 2023
        MacFossilFuel.objects.filter(operator=self.allowed_entity).update(unit="kg")

        response = self.client.put(
            "/api/tiruert/mac-fossil-fuel/replace/",
            data=[{"fuel": "SP95", "month": 1, "volume": 300}],
            content_type="application/json",
            QUERY_STRING=f"entity_id={self.allowed_entity.id}&year=2023",
        )
        self.assertEqual(response.status_code, 200)
        mac = MacFossilFuel.objects.get(operator=self.allowed_entity, year=2023)
        self.assertEqual((mac.volume, mac.unit), (300, "L"))

    def test_list_and_export_convert_and_aggregate_kg(self):
        """Aggregate litres and converted kilograms without mixing periods, fuels or entities."""
        second_fuel = FossilFuel.objects.create(label="Other", nomenclature="OTHER", masse_volumique=0.5, iricc_liable=True)
        for fuel, volume, unit, period in [
            (self.fuel, 75, "kg", 1),
            (self.fuel, 150, "kg", 2),
            (second_fuel, 50, "kg", 1),
        ]:
            MacFossilFuel.objects.create(
                fuel=fuel,
                operator=self.allowed_entity,
                volume=volume,
                unit=unit,
                period=period,
                year=2023,
                start_date=date(2023, 1, 1),
                end_date=date(2023, 1, 31),
            )
        MacFossilFuel.objects.create(
            fuel=self.fuel,
            operator=self.allowed_entity,
            volume=500,
            unit="kg",
            period=202401,
            year=2024,
            start_date=date(2024, 1, 1),
            end_date=date(2024, 1, 31),
        )
        original_macs = list(MacFossilFuel.objects.order_by("id").values_list("id", "volume", "unit"))

        params = {"entity_id": self.allowed_entity.id, "year": 2023}
        response = self.client.get("/api/tiruert/mac-fossil-fuel/", params)
        self.assertEqual(response.status_code, 200)
        results = response.json()["results"]
        self.assertEqual(
            {(row["fuel"], row["period"]): row["volume"] for row in results},
            {("SP95", 1): 200, ("SP95", 2): 200, ("OTHER", 1): 100},
        )
        self.assertEqual(len(results), 3)
        mixed = next(row for row in results if row["fuel"] == "SP95" and row["period"] == 1)
        self.assertEqual(mixed, {"fuel": "SP95", "volume": 200, "period": 1, "year": 2023})

        page = self.client.get("/api/tiruert/mac-fossil-fuel/", {**params, "page_size": 1})
        self.assertEqual(page.json()["count"], 3)
        self.assertEqual(len(page.json()["results"]), 1)
        pages = [
            self.client.get("/api/tiruert/mac-fossil-fuel/", {**params, "page_size": 1, "page": number}).json()["results"][0]
            for number in range(1, 4)
        ]
        self.assertEqual(pages, results)
        with patch.object(MacFossilFuelViewSet, "pagination_class", None):
            unpaginated = self.client.get("/api/tiruert/mac-fossil-fuel/", params)
        self.assertEqual(unpaginated.json(), results)

        response = self.client.get(self.url, params)
        self.assertEqual(response.status_code, 200)
        sheet = openpyxl.load_workbook(BytesIO(response.content)).active
        self.assertEqual(
            {sheet.cell(row=row, column=3).value: sheet.cell(row=row, column=4).value for row in range(2, 4)},
            {"SP95": 400, "OTHER": 100},
        )
        self.assertEqual(sheet.max_row, 3)
        self.assertEqual(list(MacFossilFuel.objects.order_by("id").values_list("id", "volume", "unit")), original_macs)

    def test_invalid_density_rejected_for_kg_only(self):
        """Reject invalid conversion densities without rejecting litres alone."""
        self.fuel.masse_volumique = 0
        self.fuel.save(update_fields=["masse_volumique"])
        params = {"entity_id": self.allowed_entity.id, "year": 2023}
        for endpoint in ["/api/tiruert/mac-fossil-fuel/", self.url]:
            self.assertEqual(self.client.get(endpoint, params).status_code, 200)
        MacFossilFuel.objects.create(
            fuel=self.fuel,
            operator=self.allowed_entity,
            volume=75,
            unit="kg",
            period=1,
            year=2023,
            start_date=date(2023, 1, 1),
            end_date=date(2023, 1, 31),
        )
        for density in [0, -0.75]:
            with self.subTest(density=density):
                self.fuel.masse_volumique = density
                self.fuel.save(update_fields=["masse_volumique"])
                for endpoint in ["/api/tiruert/mac-fossil-fuel/", self.url]:
                    response = self.client.get(endpoint, params)
                    self.assertEqual(response.status_code, 400)
                    self.assertIn("masse_volumique", response.json())

    def test_kg_macs_in_another_year_do_not_block_liter_reads(self):
        """Invalid densities outside the requested operator and year do not block reads."""
        invalid_fuel = FossilFuel.objects.create(
            label="Invalid density", nomenclature="INVALID", masse_volumique=0, iricc_liable=True
        )
        MacFossilFuel.objects.create(
            fuel=invalid_fuel,
            operator=self.allowed_entity,
            volume=2,
            unit="kg",
            period=202401,
            year=2024,
            start_date=date(2024, 1, 1),
            end_date=date(2024, 1, 31),
        )
        MacFossilFuel.objects.create(
            fuel=invalid_fuel,
            operator=self.other_entity,
            volume=2,
            unit="kg",
            period=202301,
            year=2023,
            start_date=date(2023, 1, 1),
            end_date=date(2023, 1, 31),
        )
        for endpoint in ["/api/tiruert/mac-fossil-fuel/", self.url]:
            with self.subTest(endpoint=endpoint):
                response = self.client.get(endpoint, {"entity_id": self.allowed_entity.id, "year": 2023})
                self.assertEqual(response.status_code, 200)

    @patch("tiruert.views.mac_fossil_fuel.mixins.replace.DeclarationPeriodService.get_current_declaration_year")
    def test_non_iricc_macs_are_hidden_preserved_and_cannot_be_submitted(self, get_current_declaration_year):
        """Expose and replace only eligible MACs, preserving imported non-IRICC L and kg."""
        get_current_declaration_year.return_value = 2023
        excluded_fuel = FossilFuel.objects.create(label="Excluded", nomenclature="EXCLUDED", iricc_liable=False)
        excluded = [
            MacFossilFuel.objects.create(
                fuel=excluded_fuel,
                operator=self.allowed_entity,
                volume=50,
                unit=unit,
                period=202301,
                year=2023,
                start_date=date(2023, 1, 1),
                end_date=date(2023, 1, 31),
            )
            for unit in ["L", "kg"]
        ]
        params = {"entity_id": self.allowed_entity.id, "year": 2023}
        response = self.client.get("/api/tiruert/mac-fossil-fuel/", params)
        self.assertEqual(response.status_code, 200)
        self.assertEqual([mac["volume"] for mac in response.json()["results"]], [100])
        response = self.client.get(self.url, params)
        self.assertEqual(response.status_code, 200)
        sheet = openpyxl.load_workbook(BytesIO(response.content)).active
        self.assertEqual((sheet.max_row, sheet.cell(row=2, column=4).value), (2, 100))

        for fuel, expected_status in [("SP95", 200), ("EXCLUDED", 400)]:
            response = self.client.put(
                "/api/tiruert/mac-fossil-fuel/replace/",
                data=[{"fuel": fuel, "month": 1, "volume": 300}],
                content_type="application/json",
                QUERY_STRING=f"entity_id={self.allowed_entity.id}&year=2023",
            )
            self.assertEqual(response.status_code, expected_status)
            for mac in excluded:
                mac.refresh_from_db()
                self.assertEqual(mac.volume, 50)
            self.assertEqual(
                set(MacFossilFuel.all_objects.filter(pk__in=[mac.pk for mac in excluded]).values_list("unit", flat=True)),
                {"L", "kg"},
            )
        self.assertEqual(MacFossilFuel.objects.get(operator=self.allowed_entity, fuel=self.fuel, year=2023).volume, 300)


class MacFossilFuelExportViewSetPermissionsTest(TestCase, PermissionTestMixin):
    def test_mac_fossil_fuel_export_uses_objectives_permission(self):
        self.assertViewPermissions(
            MacFossilFuelViewSet,
            [
                (
                    ["export_macfossilfuel_to_excel", "list"],
                    [HasTiruertRightsObjectives()],
                ),
                (
                    ["replace"],
                    [HasTiruertWriteRights()],
                ),
            ],
        )


class MacFossilFuelDensityTest(SimpleTestCase):
    def test_invalid_density_values_are_rejected(self):
        for density in [float("nan"), float("inf"), float("-inf"), None, "invalid", 0, -1]:
            with self.subTest(density=density), self.assertRaises(ValidationError):
                validate_density(density)

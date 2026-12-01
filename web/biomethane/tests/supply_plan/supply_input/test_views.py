from django.contrib.contenttypes.models import ContentType
from django.test import TestCase
from django.urls import reverse
from rest_framework import status

from biomethane.factories import BiomethaneSupplyInputFactory, BiomethaneSupplyPlanFactory
from biomethane.factories.contract import BiomethaneContractFactory
from biomethane.factories.production_unit import BiomethaneProductionUnitFactory
from biomethane.models import BiomethaneFeedstockTariffCoefficient
from biomethane.models.biomethane_supply_input import BiomethaneSupplyInput
from biomethane.services.annual_declaration import BiomethaneAnnualDeclarationService
from core.models import Department, Entity, ExternalAdminRights, MatierePremiere
from core.tests_utils import setup_current_user
from entity.models import EntityScope


def create_dreal(departments=None):
    if departments is None:
        departments = []

    dreal = Entity.objects.create(
        name="Test DREAL",
        entity_type=Entity.EXTERNAL_ADMIN,
    )
    ExternalAdminRights.objects.create(entity=dreal, right=ExternalAdminRights.DREAL)
    for department in departments:
        EntityScope.objects.create(
            entity=dreal, content_type=ContentType.objects.get_for_model(Department), object_id=department.id
        )

    return dreal


def create_supply_plan_and_inputs(producer, year, inputs_count=10):
    supply_plan = BiomethaneSupplyPlanFactory.create(producer=producer, year=year)

    supply_inputs = BiomethaneSupplyInputFactory.create_batch(inputs_count, supply_plan=supply_plan)

    return supply_inputs


class BiomethaneSupplyInputViewSetTests(TestCase):
    fixtures = ["json/countries.json"]

    def setUp(self):
        self.dept_01 = Department.objects.create(code_dept="01", name="Ain")
        self.dept_02 = Department.objects.create(code_dept="02", name="Aisne")
        self.dreal = create_dreal([self.dept_01])

        self.producer_entity = Entity.objects.create(
            name="Test Producer",
            entity_type=Entity.BIOMETHANE_PRODUCER,
        )

        self.producer_entity_2 = Entity.objects.create(
            name="Test Producer 2",
            entity_type=Entity.BIOMETHANE_PRODUCER,
        )

        self.producer_entity_3 = Entity.objects.create(
            name="Test Producer 3",
            entity_type=Entity.BIOMETHANE_PRODUCER,
        )

        BiomethaneProductionUnitFactory.create(producer=self.producer_entity_2, department=self.dept_01)
        BiomethaneProductionUnitFactory.create(producer=self.producer_entity_3, department=self.dept_02)

        self.user = setup_current_user(
            self,
            "tester@carbure.local",
            "Tester",
            "gogogo",
            [(self.producer_entity, "RW")],
        )

        self.matiere_mais = MatierePremiere.objects.create(
            name="Maïs",
            name_en="Corn",
            code="MAIS",
            is_methanogenic=True,
        )

        self.matiere_residus = MatierePremiere.objects.create(
            name="Résidus",
            name_en="Residues",
            code="RESIDUS",
            is_methanogenic=True,
        )

        self.supply_plan = BiomethaneSupplyPlanFactory.create(
            producer=self.producer_entity, year=BiomethaneAnnualDeclarationService.get_current_declaration_year()
        )
        BiomethaneContractFactory.create(producer=self.producer_entity, tariff_reference="2011")
        BiomethaneFeedstockTariffCoefficient.objects.create(
            feedstock=self.matiere_mais,
            regime=BiomethaneFeedstockTariffCoefficient.AT_2011,
            coefficient=BiomethaneFeedstockTariffCoefficient.P2,
        )

        self.supply_input = BiomethaneSupplyInputFactory.create(
            supply_plan=self.supply_plan, feedstock=self.matiere_mais, material_unit=BiomethaneSupplyInput.WET
        )

        self.current_year = BiomethaneAnnualDeclarationService.get_current_declaration_year()
        self.url_base = reverse("biomethane-supply-input-list")
        self.base_params = {"entity_id": self.producer_entity.id, "year": self.current_year}

    def test_list_supply_inputs_success(self):
        """Test successful retrieval of supply inputs."""
        params = {**self.base_params, "year": 2020}

        response = self.client.get(self.url_base, params)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["results"]), 0)

    def test_list_empty_supply_inputs_for_producer_without_contract(self):
        """A producer can still list their own empty supply plan without a contract."""
        self.producer_entity.biomethane_contract.delete()

        response = self.client.get(self.url_base, {**self.base_params, "year": 2020})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["results"], [])

    def test_list_supply_inputs_success_with_no_supply_plan(self):
        """Test successful retrieval of supply inputs when no existing supply plan"""
        self.supply_input.volume = 100.0
        self.supply_input.save(update_fields=["volume"])
        BiomethaneSupplyInputFactory.create(
            supply_plan=self.supply_plan,
            feedstock=self.matiere_mais,
            material_unit=BiomethaneSupplyInput.DRY,
            dry_matter_ratio_percent=24.0,
            volume=200.0,
        )

        response = self.client.get(self.url_base, self.base_params)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["results"]), 2)

        by_unit = {item["material_unit"]: item for item in response.data["results"]}
        self.assertEqual(by_unit[BiomethaneSupplyInput.WET]["volume_tmb"], 100.0)
        self.assertEqual(by_unit[BiomethaneSupplyInput.DRY]["volume_tmb"], 833.33)
        self.assertEqual(response.data["annual_volumes_in_t"], 933.33)

    def test_create_supply_input_success(self):
        """Test successful creation of a supply input."""
        new_supply_data = {
            "supply_plan": self.supply_plan.id,
            "origin_country": "FR",
            "origin_department": "75",
            "average_weighted_distance_km": 50.0,
            "maximum_distance_km": 100.0,
            "volume": 500.0,
            "feedstock": "Maïs",
            "material_unit": "WET",
        }

        response = self.client.post(
            self.url_base, new_supply_data, content_type="application/json", query_params=self.base_params
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["feedstock"]["name"], "Maïs")
        self.assertEqual(response.data["origin_country"]["code_pays"], "FR")
        self.assertEqual(response.data["volume"], 500.0)

    def test_update_supply_input_success(self):
        """Test successful update of a supply input."""
        update_data = {
            "volume": 750.0,
            "material_unit": BiomethaneSupplyInput.WET,
            "feedstock": "Résidus",
        }

        response = self.client.patch(
            reverse("biomethane-supply-input-detail", args=[self.supply_input.id]),
            update_data,
            content_type="application/json",
            query_params=self.base_params,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["volume"], 750.0)
        self.assertEqual(response.data["feedstock"]["name"], "Résidus")

    def test_destroy_supply_input_success(self):
        """Test successful deletion of a supply input."""
        supply_input_id = self.supply_input.id
        url = reverse("biomethane-supply-input-detail", args=[supply_input_id])
        response = self.client.delete(
            url,
            query_params={"entity_id": self.producer_entity.id},
        )
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(BiomethaneSupplyInput.objects.filter(id=supply_input_id).exists())

    def test_create_supply_input_invalid_data(self):
        """Test creation of a supply input with invalid data."""
        invalid_data = {}

        response = self.client.post(
            self.url_base, invalid_data, content_type="application/json", query_params=self.base_params
        )

        self.assertEqual(response.status_code, 400)

    ### Tests for DREAL ###
    def test_admin_red_and_tariff_filters(self):
        """List can be filtered by the red II status and tariff reference."""
        setup_current_user(self, "dreal@carbure.local", "DREAL", "gogogo", [(self.dreal, "ADMIN")])
        EntityScope.objects.create(
            entity=self.dreal, content_type=ContentType.objects.get_for_model(Department), object_id=self.dept_02.id
        )
        BiomethaneContractFactory.create(producer=self.producer_entity_2, tariff_reference="2011")
        BiomethaneContractFactory.create(producer=self.producer_entity_3, tariff_reference="2023")
        Entity.objects.filter(pk=self.producer_entity_2.pk).update(is_red_ii=True)
        Entity.objects.filter(pk=self.producer_entity_3.pk).update(is_red_ii=False)
        input_2 = create_supply_plan_and_inputs(self.producer_entity_2, 2020, inputs_count=1)[0]
        input_3 = create_supply_plan_and_inputs(self.producer_entity_3, 2020, inputs_count=1)[0]
        params = {"entity_id": self.dreal.id, "year": 2020}

        for red, tariff, expected in [
            ("true", "2011", [input_2.id]),
            ("false", "2023", [input_3.id]),
            ("true", "2023", []),
        ]:
            with self.subTest(red=red, tariff=tariff):
                response = self.client.get(self.url_base, {**params, "is_red_ii": red, "tariff_reference": tariff})
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertEqual([row["id"] for row in response.data["results"]], expected)

        response = self.client.get(self.url_base, {**params, "is_red_ii": ["true", "false"]})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertCountEqual([row["id"] for row in response.data["results"]], [input_2.id, input_3.id])

        filters_url = reverse("biomethane-supply-input-filters")
        response = self.client.get(filters_url, {**params, "filter": "is_red_ii", "tariff_reference": "2023"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json(), [False])
        response = self.client.get(filters_url, {**params, "filter": "tariff_reference", "is_red_ii": "true"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json(), ["2011"])

    def test_list_supply_inputs_success_with_dreal(self):
        """Test successful retrieval of supply inputs with DREAL (only supply inputs from
        the department associated with the DREAL are returned)."""

        setup_current_user(
            self,
            "dreal@carbure.local",
            "DREAL",
            "gogogo",
            [(self.dreal, "ADMIN")],
        )
        supply_inputs_entity_2 = create_supply_plan_and_inputs(self.producer_entity_2, 2020)
        create_supply_plan_and_inputs(self.producer_entity_3, 2020)

        params = {"entity_id": self.dreal.id, "year": 2020}

        response = self.client.get(self.url_base, params)

        self.assertEqual(response.status_code, 200)
        # Only 10 inputs are returned because the DREAL has access to only one department
        self.assertEqual(len(response.data["results"]), 10)

        supply_input_ids = [input["id"] for input in response.data["results"]]
        expected_supply_input_ids = [input.id for input in supply_inputs_entity_2]

        self.assertEqual(supply_input_ids, expected_supply_input_ids)

    def test_list_supply_inputs_success_with_dreal_and_producer_id(self):
        """Test successful retrieval of supply inputs with DREAL and producer_id (in case of DREAL
        access to a specific entity)."""

        setup_current_user(
            self,
            "dreal@carbure.local",
            "DREAL",
            "gogogo",
            [(self.dreal, "ADMIN")],
        )
        supply_inputs_entity_2 = create_supply_plan_and_inputs(self.producer_entity_2, 2020)
        create_supply_plan_and_inputs(self.producer_entity_3, 2020)

        params = {"entity_id": self.dreal.id, "producer_id": self.producer_entity_2.id, "year": 2020}

        response = self.client.get(self.url_base, params)

        self.assertEqual(len(response.data["results"]), 10)

        supply_input_ids = [input["id"] for input in response.data["results"]]
        expected_supply_input_ids = [input.id for input in supply_inputs_entity_2]

        self.assertEqual(supply_input_ids, expected_supply_input_ids)

    def test_list_supply_inputs_error_with_dreal_and_not_allowed_producer_id(self):
        """Test error retrieval of supply inputs with DREAL and not allowed producer_id."""

        setup_current_user(
            self,
            "dreal@carbure.local",
            "DREAL",
            "gogogo",
            [(self.dreal, "ADMIN")],
        )
        create_supply_plan_and_inputs(self.producer_entity_3, 2020)

        params = {"entity_id": self.dreal.id, "producer_id": self.producer_entity_3.id, "year": 2020}

        response = self.client.get(self.url_base, params)

        self.assertEqual(response.status_code, 403)

    def test_list_empty_supply_inputs_forbidden_for_out_of_scope_producer_without_contract(self):
        """An empty targeted list still checks DREAL object permissions without a contract."""
        setup_current_user(self, "dreal@carbure.local", "DREAL", "gogogo", [(self.dreal, "ADMIN")])
        params = {"entity_id": self.dreal.id, "producer_id": self.producer_entity_3.id, "year": 2020}

        response = self.client.get(self.url_base, params)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_list_empty_supply_inputs_checks_target_contract(self):
        """An existing contract remains subject to DREAL department permissions."""
        setup_current_user(self, "dreal@carbure.local", "DREAL", "gogogo", [(self.dreal, "ADMIN")])
        for producer in (self.producer_entity_2, self.producer_entity_3):
            BiomethaneContractFactory.create(producer=producer)

        for producer, expected in (
            (self.producer_entity_2, status.HTTP_200_OK),
            (self.producer_entity_3, status.HTTP_403_FORBIDDEN),
        ):
            with self.subTest(producer=producer.id):
                params = {"entity_id": self.dreal.id, "producer_id": producer.id, "year": 2020}
                response = self.client.get(self.url_base, params)
                self.assertEqual(response.status_code, expected)

    def test_list_empty_supply_inputs_for_biomethane_external_admin_without_producer(self):
        """DREAL and ADEME can list an empty filtered global supply plan."""
        ademe = Entity.objects.create(name="Test ADEME", entity_type=Entity.EXTERNAL_ADMIN)
        ExternalAdminRights.objects.create(entity=ademe, right=ExternalAdminRights.ADEME)

        for entity in (self.dreal, ademe):
            with self.subTest(entity=entity.name):
                setup_current_user(self, f"{entity.id}@carbure.local", entity.name, "gogogo", [(entity, "ADMIN")])
                response = self.client.get(self.url_base, {"entity_id": entity.id, "year": 2020})

                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertEqual(response.data["results"], [])

    def test_list_supply_inputs_error_with_producer_using_producer_id_param(self):
        """Test that a producer cannot use producer_id param to access another producer's data (IDOR protection)."""
        create_supply_plan_and_inputs(self.producer_entity, 2020)
        create_supply_plan_and_inputs(self.producer_entity_2, 2020)

        # Authenticated as producer_entity but requesting producer_entity_2's data via producer_id
        params = {"entity_id": self.producer_entity.id, "producer_id": self.producer_entity_2.id, "year": 2020}

        response = self.client.get(self.url_base, params)

        self.assertEqual(response.status_code, 403)

    def test_tariff_coefficient_proportions_success(self):
        """Test volume-weighted tariff coefficient proportions for the supply plan."""
        self.supply_input.volume = 500
        self.supply_input.save(update_fields=["volume"])

        url = reverse("biomethane-supply-input-tariff-coefficient-proportions")
        response = self.client.get(url, self.base_params)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["tariff_coefficients"]["p2"], 100.0)
        self.assertEqual(response.data["tariff_coefficients"]["p1"], 0.0)
        self.assertEqual(response.data["primary_crop"], 0.0)

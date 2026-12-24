from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from core.models import Entity
from core.tests_utils import setup_current_user
from solid_biomass.factories.energy_installation import EnergyInstallationFactory
from solid_biomass.models import EnergyInstallation
from traceability.factories import ActionFactory
from traceability.models import Industry


class SolidBiomassActionOrderingTest(TestCase):
    fixtures = ["json/countries.json"]

    def setUp(self):
        self.entity = Entity.objects.create(name="Biomass producer", entity_type=Entity.SOLID_BIOMASS_ENERGY_PRODUCER)
        setup_current_user(self, "biomass-ordering@carbure.local", "Tester", "password", [(self.entity, "RW")])
        installation = EnergyInstallationFactory.create(
            producer=self.entity,
            production_type=EnergyInstallation.COGENERATION,
            thermal_efficiency=50,
            electrical_efficiency=35,
            useful_temperature=150,
        )
        self.lower_reduction = ActionFactory.create(
            holder=self.entity,
            site=installation,
            industry=Industry.SOLID_BIOMASS,
            working_date="2024-12-31",
            quantity=Decimal("20"),
            eec=Decimal("10"),
        )
        self.higher_reduction = ActionFactory.create(
            holder=self.entity,
            site=installation,
            industry=Industry.SOLID_BIOMASS,
            working_date="2026-12-31",
            quantity=Decimal("10"),
            eec=Decimal("5"),
        )
        self.url = reverse("traceability-action-list")
        self.query = {"entity_id": self.entity.pk, "industry": Industry.SOLID_BIOMASS}

    def test_orders_by_each_ghg_reduction_before_pagination(self):
        for field in ("ghg_reduction_heat", "ghg_reduction_electricity", "ghg_reduction_sort_key"):
            for prefix, expected in (
                ("", [self.lower_reduction.pk, self.higher_reduction.pk]),
                ("-", [self.higher_reduction.pk, self.lower_reduction.pk]),
            ):
                with self.subTest(order_by=f"{prefix}{field}"):
                    ids = []
                    for page in (1, 2):
                        response = self.client.get(
                            self.url, {**self.query, "order_by": f"{prefix}{field}", "page_size": 1, "page": page}
                        )
                        self.assertEqual(response.status_code, 200)
                        self.assertEqual(response.data["count"], 2)
                        ids.extend(row["id"] for row in response.data["results"])
                    self.assertEqual(ids, expected)

    def test_orders_by_sum_of_available_reductions(self):
        heat_site = EnergyInstallationFactory.create(production_type=EnergyInstallation.HEAT, thermal_efficiency=50)
        electricity_site = EnergyInstallationFactory.create(
            production_type=EnergyInstallation.ELECTRICITY, electrical_efficiency=35
        )
        heat = ActionFactory.create(holder=self.entity, site=heat_site, industry=Industry.SOLID_BIOMASS, eec=Decimal("10"))
        electricity = ActionFactory.create(
            holder=self.entity, site=electricity_site, industry=Industry.SOLID_BIOMASS, eec=Decimal("10")
        )
        for order, expected in (
            ("ghg_reduction_sort_key", [heat.pk, electricity.pk, self.lower_reduction.pk, self.higher_reduction.pk]),
            ("-ghg_reduction_sort_key", [self.higher_reduction.pk, self.lower_reduction.pk, electricity.pk, heat.pk]),
        ):
            with self.subTest(order_by=order):
                response = self.client.get(self.url, {**self.query, "order_by": order})
                self.assertEqual(response.status_code, 200)
                self.assertEqual([row["id"] for row in response.data["results"]], expected)

    def test_orders_by_common_action_fields(self):
        response = self.client.get(self.url, {**self.query, "order_by": "quantity"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [row["id"] for row in response.data["results"]], [self.higher_reduction.pk, self.lower_reduction.pk]
        )

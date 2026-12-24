from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django_filters import NumberFilter, OrderingFilter

from core.models import Entity
from core.tests_utils import setup_current_user
from solid_biomass.factories.energy_installation import EnergyInstallationFactory
from solid_biomass.handlers.action import SolidBiomassActionHandler
from solid_biomass.models import EnergyInstallation
from traceability.factories import ActionFactory
from traceability.filters import ActionFilter
from traceability.handlers.action import ActionIndustryHandler
from traceability.models import Action, Industry
from traceability.serializers.action import ActionSerializer
from traceability.views.action import ActionViewset


class AnnotatedActionFilter(ActionFilter):
    min_reduction = NumberFilter(field_name="ghg_reduction_heat", lookup_expr="gte")
    order_by = OrderingFilter(fields=(("ghg_reduction_heat", "ghg_reduction_heat"),))


class AnnotationHookTest(SimpleTestCase):
    def test_view_uses_default_classes_without_a_handler(self):
        view = ActionViewset()
        view.request = SimpleNamespace()

        self.assertIs(view.get_serializer_class(), ActionSerializer)
        self.assertIs(view.get_filterset_class(), ActionFilter)

    def test_view_uses_handler_classes(self):
        view = ActionViewset()
        view.request = SimpleNamespace(handler=SolidBiomassActionHandler())

        self.assertIs(view.get_serializer_class(), SolidBiomassActionHandler.get_serializer_class())
        with patch.object(SolidBiomassActionHandler, "get_filterset_class", return_value=AnnotatedActionFilter):
            self.assertIs(view.get_filterset_class(), AnnotatedActionFilter)

    def test_default_hook_returns_the_original_queryset(self):
        queryset = Action.unannotated.all()
        self.assertIs(ActionIndustryHandler.enrich_queryset(queryset), queryset)

    def test_writes_skip_annotations_and_status_keeps_its_lock(self):
        for method, action in (("POST", "status"), ("POST", "bulk_status"), ("POST", "create"), ("DELETE", "destroy")):
            with self.subTest(method=method, action=action):
                queryset = Action.unannotated.all()
                handler = SimpleNamespace(industry=Industry.H2, admin_permission=None, enrich_queryset=Mock())
                view = ActionViewset()
                view.action = action
                view.queryset = queryset
                view.request = SimpleNamespace(method=method, handler=handler, entity=Entity(pk=1))
                result = view.get_queryset()
                handler.enrich_queryset.assert_not_called()
                self.assertEqual(result.query.select_for_update, action == "status")


class ActionViewsetAnnotationTest(TestCase):
    fixtures = ["json/countries.json"]

    def setUp(self):
        self.entity = Entity.objects.create(name="Biomass heat producer", entity_type=Entity.SOLID_BIOMASS_ENERGY_PRODUCER)
        setup_current_user(self, "annotations@carbure.local", "Tester", "password", [(self.entity, "RW")])
        self.installation = EnergyInstallationFactory.create(
            producer=self.entity, production_type=EnergyInstallation.HEAT, thermal_efficiency=85
        )
        self.lot = ActionFactory.create(
            holder=self.entity,
            site=self.installation,
            industry=Industry.SOLID_BIOMASS,
            working_date="2024-12-31",
            eec=Decimal("10"),
        )
        other_installation = EnergyInstallationFactory.create(
            production_type=EnergyInstallation.HEAT, thermal_efficiency=100
        )
        self.better_lot = ActionFactory.create(
            holder=self.entity,
            site=other_installation,
            industry=Industry.SOLID_BIOMASS,
            working_date="2026-12-31",
            eec=Decimal("5"),
        )
        self.outsider = ActionFactory.create(industry=Industry.SOLID_BIOMASS)
        self.other_industry = ActionFactory.create(holder=self.entity, industry=Industry.H2)
        self.query = {"entity_id": self.entity.pk, "industry": Industry.SOLID_BIOMASS}
        self.enterContext(patch.object(SolidBiomassActionHandler, "get_filterset_class", return_value=AnnotatedActionFilter))

    def test_annotation_runs_after_access_scoping(self):
        scoped_ids = []
        enrich_queryset = SolidBiomassActionHandler.enrich_queryset

        def capture(queryset):
            scoped_ids.append(list(queryset.values_list("pk", flat=True)))
            return enrich_queryset(queryset)

        with patch.object(SolidBiomassActionHandler, "enrich_queryset", side_effect=capture):
            response = self.client.get(reverse("traceability-action-list"), self.query)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(scoped_ids)
        for ids in scoped_ids:
            self.assertCountEqual(ids, [self.lot.pk, self.better_lot.pk])

    def test_annotations_can_filter_and_sort_before_pagination_and_survive_enrichment(self):
        response = self.client.get(
            reverse("traceability-action-list"),
            {**self.query, "min_reduction": 85, "order_by": "-ghg_reduction_heat", "page_size": 1},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 2)
        self.assertEqual(len(response.data["results"]), 1)
        row = response.data["results"][0]
        self.assertEqual(row["id"], self.better_lot.pk)
        self.assertEqual(row["ghg_reduction_heat"], "93.75")
        self.assertIsNone(row["ghg_reduction_electricity"])
        self.assertIn("total", row["total_emissions"])
        self.assertEqual(row["inherited_fields"]["origin_material"]["id"], self.better_lot.material_id)

    def test_retrieve_keeps_industry_annotations_and_common_fields(self):
        response = self.client.get(reverse("traceability-action-detail", args=[self.lot.pk]), self.query)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["ghg_reduction_heat"], "85.29")
        self.assertIsNone(response.data["ghg_reduction_electricity"])
        self.assertIn("total", response.data["total_emissions"])

    def test_retrieve_serializes_electricity_and_cogeneration_reductions(self):
        for production_type, heat, electricity in (
            (EnergyInstallation.ELECTRICITY, None, "84.39"),
            (EnergyInstallation.COGENERATION, "91.60", "89.64"),
        ):
            with self.subTest(production_type=production_type):
                self.installation.production_type = production_type
                self.installation.thermal_efficiency = 50
                self.installation.electrical_efficiency = 35
                self.installation.useful_temperature = 150
                self.installation.save()

                response = self.client.get(reverse("traceability-action-detail", args=[self.lot.pk]), self.query)

                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data["ghg_reduction_heat"], heat)
                self.assertEqual(response.data["ghg_reduction_electricity"], electricity)

    def test_retrieve_serializes_null_reductions_without_a_site(self):
        self.lot.site = None
        self.lot.save()

        response = self.client.get(reverse("traceability-action-detail", args=[self.lot.pk]), self.query)

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.data["ghg_reduction_heat"])
        self.assertIsNone(response.data["ghg_reduction_electricity"])

    def test_years_and_filter_options_can_use_industry_annotations(self):
        years = self.client.get(reverse("traceability-action-get-years"), {**self.query, "min_reduction": 90})
        self.assertEqual(years.status_code, 200)
        self.assertEqual(years.data, [2026])
        options = self.client.get(
            reverse("traceability-action-filters"), {**self.query, "min_reduction": 90, "filter": "material"}
        )
        self.assertEqual(options.status_code, 200)
        self.assertEqual(options.data, [self.better_lot.material.code])

    def test_head_supports_the_same_annotation_filters(self):
        response = self.client.head(reverse("traceability-action-list"), {**self.query, "min_reduction": 90})
        self.assertEqual(response.status_code, 200)

    def test_filter_options_include_handler_filters(self):
        response = self.client.get(
            reverse("traceability-action-filters"), {**self.query, "filter": "min_reduction", "min_reduction": 95}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual([value.quantize(Decimal("0.01")) for value in response.data], [Decimal("85.29"), Decimal("93.75")])

    def test_page_enrichment_preserves_order_and_industry_values(self):
        queryset = SolidBiomassActionHandler.enrich_queryset(Action.objects.filter(pk__in=[self.lot.pk, self.better_lot.pk]))
        page = list(queryset.order_by("-ghg_reduction_heat"))
        view = ActionViewset()
        view.request = SimpleNamespace(entity=self.entity, handler=SolidBiomassActionHandler)
        enriched = view.enrich_actions(page)
        self.assertEqual([action.pk for action in enriched], [action.pk for action in page])
        self.assertEqual([action.ghg_reduction_heat for action in enriched], [action.ghg_reduction_heat for action in page])
        self.assertIn("total", enriched[0].total_emissions)
        self.assertEqual(enriched[0].inherited_fields["origin_material"].pk, self.better_lot.material_id)

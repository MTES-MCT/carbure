from decimal import Decimal

from django.db.models import Value
from django.test import TestCase

from core.models import Entity
from entity.factories.entity import EntityFactory
from solid_biomass.factories.energy_installation import EnergyInstallationFactory
from solid_biomass.models import EnergyInstallation
from solid_biomass.services.ghg_reduction import annotate_ghg_reduction
from traceability.factories import ActionFactory
from traceability.models import Action, Industry


class GhgReductionAnnotationTest(TestCase):
    fixtures = ["json/countries.json"]

    @classmethod
    def setUpTestData(cls):
        cls.entity = EntityFactory.create(name="GHG energy producer", entity_type=Entity.SOLID_BIOMASS_ENERGY_PRODUCER)
        cls.installation = EnergyInstallationFactory.create(
            producer=cls.entity, production_type=EnergyInstallation.HEAT, thermal_efficiency=85
        )
        cls.lot = ActionFactory.create(
            holder=cls.entity, site=cls.installation, industry=Industry.SOLID_BIOMASS, type=Action.CONSUME, eec=Decimal("10")
        )

    def setUp(self):
        self.queryset = Action.unannotated.filter(pk=self.lot.pk)

    def reductions(self, **references):
        self.installation.save()
        return (
            annotate_ghg_reduction(self.queryset, **references)
            .values_list("ghg_reduction_heat", "ghg_reduction_electricity")
            .get()
        )

    def assert_reductions(self, heat=None, electricity=None):
        actual = self.reductions()
        for value, expected in zip(actual, (heat, electricity)):
            if expected is None:
                self.assertIsNone(value)
            else:
                self.assertIsInstance(value, Decimal)
                self.assertEqual(value.quantize(Decimal("0.01")), Decimal(expected))

    def test_heat_uses_the_action_site_and_percent_efficiency(self):
        self.assert_reductions(heat="85.29")

    def test_each_action_uses_its_site_independently_of_its_holder(self):
        installation = EnergyInstallationFactory.create(
            production_type=EnergyInstallation.ELECTRICITY, electrical_efficiency=35
        )
        electricity_lot = ActionFactory.create(
            holder=self.entity, site=installation, industry=Industry.SOLID_BIOMASS, eec=Decimal("10")
        )
        other_holder_lot = ActionFactory.create(site=self.installation, industry=Industry.SOLID_BIOMASS, eec=Decimal("10"))
        ids = [self.lot.pk, electricity_lot.pk, other_holder_lot.pk]
        with self.assertNumQueries(1):
            results = {lot.pk: lot for lot in annotate_ghg_reduction(Action.unannotated.filter(pk__in=ids))}
        for pk in (self.lot.pk, other_holder_lot.pk):
            self.assertEqual(results[pk].ghg_reduction_heat.quantize(Decimal("0.01")), Decimal("85.29"))
            self.assertIsNone(results[pk].ghg_reduction_electricity)
        self.assertIsNone(results[electricity_lot.pk].ghg_reduction_heat)
        self.assertEqual(results[electricity_lot.pk].ghg_reduction_electricity.quantize(Decimal("0.01")), Decimal("84.39"))

    def test_electricity_uses_its_own_efficiency_and_comparator(self):
        self.installation.production_type = EnergyInstallation.ELECTRICITY
        self.installation.electrical_efficiency = 35
        self.installation.thermal_efficiency = None
        self.assert_reductions(electricity="84.39")

    def test_sums_all_red_emission_posts_and_subtracts_savings(self):
        self.lot.eec = Decimal("4")
        self.lot.el = Decimal("3")
        self.lot.ep = Decimal("5")
        self.lot.etd = Decimal("2")
        self.lot.eu = Decimal("1")
        self.lot.esca = Decimal("2")
        self.lot.eccs = Decimal("1")
        self.lot.eccr = Decimal("2")
        self.lot.ei = Decimal("100")  # The hydrogen-only field must not enter the biomass calculation.
        self.lot.save()
        self.assert_reductions(heat="85.29")

    def test_cogeneration_allocates_emissions_using_carnot(self):
        self.installation.production_type = EnergyInstallation.COGENERATION
        self.installation.electrical_efficiency = 35
        self.installation.thermal_efficiency = 50
        self.installation.useful_temperature = 150
        self.assert_reductions(heat="91.60", electricity="89.64")

    def test_cogeneration_uses_actual_temperature_below_150_degrees(self):
        self.installation.production_type = EnergyInstallation.COGENERATION
        self.installation.electrical_efficiency = 35
        self.installation.thermal_efficiency = 50
        self.installation.useful_temperature = 80
        self.assert_reductions(heat="93.89", electricity="88.20")

    def test_missing_site_produces_null(self):
        self.lot.site = None
        self.lot.save()
        self.assert_reductions()

    def test_site_without_energy_installation_produces_null(self):
        lot = ActionFactory.create(holder=self.entity, industry=Industry.SOLID_BIOMASS)
        self.queryset = Action.unannotated.filter(pk=lot.pk)
        self.assert_reductions()

    def test_missing_or_unknown_production_type_produces_null(self):
        for production_type in (None, "", "UNKNOWN"):
            with self.subTest(production_type=production_type):
                self.installation.production_type = production_type
                self.assert_reductions()

    def test_missing_zero_or_invalid_efficiency_produces_null(self):
        for production_type, field in (
            (EnergyInstallation.HEAT, "thermal_efficiency"),
            (EnergyInstallation.ELECTRICITY, "electrical_efficiency"),
        ):
            self.installation.production_type = production_type
            for efficiency in (None, 0, -1, 101):
                with self.subTest(production_type=production_type, efficiency=efficiency):
                    setattr(self.installation, field, efficiency)
                    self.assert_reductions()

    def test_cogeneration_needs_both_efficiencies_and_a_positive_temperature(self):
        self.installation.production_type = EnergyInstallation.COGENERATION
        for field, invalid_values in (
            ("thermal_efficiency", (None, 0)),
            ("electrical_efficiency", (None, 0)),
            ("useful_temperature", (None, 0, -273.15)),
        ):
            for value in invalid_values:
                with self.subTest(field=field, value=value):
                    self.installation.thermal_efficiency = 50
                    self.installation.electrical_efficiency = 35
                    self.installation.useful_temperature = 150
                    setattr(self.installation, field, value)
                    self.assert_reductions()

    def test_zero_and_negative_fuel_emissions_and_negative_savings_are_not_clamped(self):
        for emissions, saving in (("0", "100.00"), ("-10", "114.71"), ("100", "-47.06")):
            with self.subTest(emissions=emissions):
                self.lot.eec = Decimal(emissions)
                self.lot.save()
                self.assert_reductions(heat=saving)

    def test_explicit_coal_replacement_comparator(self):
        heat, electricity = self.reductions(heat_reference=Decimal("124"))
        self.assertEqual(heat.quantize(Decimal("0.01")), Decimal("90.51"))
        self.assertIsNone(electricity)

    def test_explicit_outermost_region_comparator(self):
        self.installation.production_type = EnergyInstallation.ELECTRICITY
        self.installation.electrical_efficiency = 35
        heat, electricity = self.reductions(electricity_reference=Decimal("212"))
        self.assertIsNone(heat)
        self.assertEqual(electricity.quantize(Decimal("0.01")), Decimal("86.52"))

    def test_unrelated_rows_are_preserved_with_null_reductions(self):
        other_industry = ActionFactory.create(holder=self.entity, site=self.installation, industry=Industry.H2)
        child = ActionFactory.create(
            holder=self.entity, site=self.installation, industry=Industry.SOLID_BIOMASS, parent=self.lot
        )
        ids = [self.lot.pk, other_industry.pk, child.pk]
        results = {lot.pk: lot for lot in annotate_ghg_reduction(Action.unannotated.filter(pk__in=ids))}
        self.assertEqual(set(results), set(ids))
        self.assertIsNotNone(results[self.lot.pk].ghg_reduction_heat)
        for pk in ids[1:]:
            self.assertIsNone(results[pk].ghg_reduction_heat)
            self.assertIsNone(results[pk].ghg_reduction_electricity)
            self.assertIsNone(results[pk].ghg_reduction_sort_key)

    def test_can_filter_and_sort_in_sql_before_paginating(self):
        high_emissions = ActionFactory.create(
            holder=self.entity, site=self.installation, industry=Industry.SOLID_BIOMASS, eec=Decimal("20")
        )
        low_emissions = ActionFactory.create(
            holder=self.entity, site=self.installation, industry=Industry.SOLID_BIOMASS, eec=Decimal("5")
        )
        queryset = annotate_ghg_reduction(Action.unannotated.filter(holder=self.entity))
        top_two = queryset.order_by("-ghg_reduction_heat", "pk")[:2]
        self.assertEqual(list(top_two.values_list("pk", flat=True)), [low_emissions.pk, self.lot.pk])
        passing = queryset.filter(ghg_reduction_heat__gte=Decimal("85")).order_by("-ghg_reduction_heat")
        self.assertEqual(list(passing.values_list("pk", flat=True)), [low_emissions.pk, self.lot.pk])
        self.assertNotIn(high_emissions.pk, passing.values_list("pk", flat=True))

    def test_sort_retains_more_precision_than_the_display(self):
        close_lot = ActionFactory.create(
            holder=self.entity, site=self.installation, industry=Industry.SOLID_BIOMASS, eec=Decimal("10.00001")
        )
        queryset = annotate_ghg_reduction(Action.unannotated.filter(holder=self.entity))
        rows = list(queryset.order_by("ghg_reduction_heat", "pk"))
        self.assertEqual([lot.pk for lot in rows], [close_lot.pk, self.lot.pk])
        self.assertLess(rows[0].ghg_reduction_heat, rows[1].ghg_reduction_heat)
        self.assertEqual(
            rows[0].ghg_reduction_heat.quantize(Decimal("0.01")),
            rows[1].ghg_reduction_heat.quantize(Decimal("0.01")),
        )

    def test_preserves_the_original_manager_filters_ordering_and_annotations(self):
        ActionFactory.create(holder=self.entity, industry=Industry.SOLID_BIOMASS)
        original = Action.objects.filter(pk=self.lot.pk).annotate(existing=Value("kept")).order_by("pk")
        queryset = annotate_ghg_reduction(original)
        self.assertEqual(queryset.query.order_by, original.query.order_by)
        result = queryset.get()
        self.assertEqual(result.existing, "kept")
        self.assertEqual(result.pk, self.lot.pk)
        self.assertIsNotNone(result.ghg_reduction_heat)

    def test_annotation_is_lazy_and_fetches_reductions_in_one_query(self):
        with self.assertNumQueries(0):
            queryset = annotate_ghg_reduction(self.queryset)
        with self.assertNumQueries(1):
            result = queryset.get()
        self.assertIsNotNone(result.ghg_reduction_heat)

    def test_empty_queryset_stays_empty(self):
        with self.assertNumQueries(0):
            queryset = annotate_ghg_reduction(Action.unannotated.none())
            self.assertEqual(list(queryset), [])

    def test_rejects_unsupported_fossil_comparators(self):
        for references in ({"heat_reference": Decimal("0")}, {"electricity_reference": Decimal("94")}):
            with self.subTest(references=references):
                with self.assertRaisesMessage(ValueError, "RED fossil comparators"):
                    annotate_ghg_reduction(self.queryset, **references)

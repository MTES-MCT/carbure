from datetime import date
from types import SimpleNamespace

from django.http import QueryDict
from django.test import TestCase
from django.urls import reverse
from rest_framework import status

from core.models import Entity
from core.tests_utils import setup_current_user
from traceability.factories import ActionFactory
from traceability.filters import ActionFilter
from traceability.models import Action, Industry


class ActionFilterTest(TestCase):
    fixtures = ["json/countries.json"]

    def test_filters_by_year(self):
        entity = Entity.objects.create(name="HRS", entity_type=Entity.HRS)
        in_2023 = ActionFactory.create(holder=entity, industry=Industry.H2, working_date=date(2023, 1, 1))
        in_2025 = ActionFactory.create(holder=entity, industry=Industry.H2, working_date=date(2025, 6, 1))

        params = QueryDict(mutable=True)
        params.setlist("year", ["2025"])
        filtered = ActionFilter(params, queryset=Action.objects.all()).qs

        self.assertIn(in_2025, filtered)
        self.assertNotIn(in_2023, filtered)

    def test_filters_by_several_years(self):
        entity = Entity.objects.create(name="HRS", entity_type=Entity.HRS)
        in_2023 = ActionFactory.create(holder=entity, industry=Industry.H2, working_date=date(2023, 1, 1))
        in_2024 = ActionFactory.create(holder=entity, industry=Industry.H2, working_date=date(2024, 3, 1))
        in_2025 = ActionFactory.create(holder=entity, industry=Industry.H2, working_date=date(2025, 6, 1))
        params = QueryDict(mutable=True)
        params.setlist("year", ["2023", "2025"])

        filtered = ActionFilter(params, queryset=Action.objects.all()).qs

        self.assertIn(in_2023, filtered)
        self.assertIn(in_2025, filtered)
        self.assertNotIn(in_2024, filtered)


class SideFilterTest(TestCase):
    fixtures = ["json/countries.json"]

    def setUp(self):
        self.entity = Entity.objects.create(name="Connectée", entity_type=Entity.OPERATOR, is_tiruert_liable=True)
        self.other = Entity.objects.create(name="Autre", entity_type=Entity.OPERATOR, is_tiruert_liable=True)
        self.certificate = ActionFactory.create(
            holder=self.entity, industry=Industry.H2, parent=None, material=None, site=None
        )
        self.issued = ActionFactory.create(
            holder=self.other, industry=Industry.H2, parent=self.certificate, material=None, site=None
        )
        self.both = ActionFactory.create(
            holder=self.entity, industry=Industry.H2, parent=self.certificate, material=None, site=None
        )
        self.request = SimpleNamespace(entity=self.entity)

    def filtered(self, **params):
        query = QueryDict(mutable=True)
        for key, value in params.items():
            query[key] = value
        return ActionFilter(query, queryset=Action.objects.all(), request=self.request).qs

    def test_target_keeps_rows_held_by_the_caller(self):
        ids = set(self.filtered(side="target").values_list("id", flat=True))

        self.assertEqual(ids, {self.certificate.id, self.both.id})

    def test_source_excludes_rows_the_caller_also_holds(self):
        ids = set(self.filtered(side="source").values_list("id", flat=True))

        self.assertEqual(ids, {self.issued.id})

    def test_absent_side_keeps_every_row(self):
        ids = set(self.filtered().values_list("id", flat=True))

        self.assertEqual(ids, {self.certificate.id, self.issued.id, self.both.id})

    def test_target_holder_filters_on_the_holder_name(self):
        ids = set(self.filtered(target_holder=self.other.name).values_list("id", flat=True))

        self.assertEqual(ids, {self.issued.id})

    def test_source_holder_filters_on_the_parent_holder_name(self):
        ids = set(self.filtered(source_holder=self.entity.name).values_list("id", flat=True))

        self.assertEqual(ids, {self.issued.id, self.both.id})

    def test_unknown_side_returns_400(self):
        setup_current_user(self, "liable@carbure.local", "Liable", "password", [(self.entity, "RO")])

        response = self.client.get(
            reverse("traceability-action-list"),
            {"entity_id": self.entity.id, "industry": Industry.H2, "side": "unknown"},
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("side", response.data)

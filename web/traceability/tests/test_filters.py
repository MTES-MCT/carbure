from datetime import date

from django.http import QueryDict
from django.test import TestCase

from core.models import Entity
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

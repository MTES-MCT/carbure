import json
from datetime import date
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from rest_framework import status

from core.models import Entity
from core.tests_utils import setup_current_user
from traceability.factories import ActionFactory
from traceability.models import Action, ActionStatus, Industry


class ActionCombinationsTest(TestCase):
    fixtures = ["json/countries.json"]

    def setUp(self):
        self.entity = Entity.objects.create(name="HRS", entity_type=Entity.HRS)
        self.other = Entity.objects.create(name="Other", entity_type=Entity.HRS)
        setup_current_user(self, "tester@carbure.local", "Tester", "password", [(self.entity, "RW")])

        self.list_url = reverse("traceability-action-list")
        self.counts_url = reverse("traceability-action-counts")
        self.params = {"entity_id": self.entity.id, "industry": Industry.H2}

        self.valorize_created = self.action("CERT-AAA", Action.VALORIZE, ActionStatus.CREATED, date(2024, 6, 1))
        self.valorize_created_other = self.action("CERT-BBB", Action.VALORIZE, ActionStatus.CREATED, date(2024, 6, 1))
        self.valorize_accepted = self.action("CERT-ACC", Action.VALORIZE, ActionStatus.ACCEPTED, date(2024, 6, 1))
        self.transfer_created = self.action("CERT-TC", Action.TRANSFER, ActionStatus.CREATED, date(2024, 6, 1))
        self.transfer_accepted = self.action("CERT-TA", Action.TRANSFER, ActionStatus.ACCEPTED, date(2024, 6, 1))
        self.transfer_accepted_old = self.action("CERT-OLD", Action.TRANSFER, ActionStatus.ACCEPTED, date(2020, 1, 1))
        self.exhausted = self.action("CERT-OUT", Action.VALORIZE, ActionStatus.CREATED, date(2024, 6, 1), Decimal("30"))
        self.action(
            "CERT-CHILD",
            Action.CONSUME,
            ActionStatus.PENDING,
            date(2024, 6, 1),
            Decimal("30"),
            parent=self.exhausted,
        )
        self.issued = self.action(
            "CERT-SENT",
            Action.TRANSFER,
            ActionStatus.PENDING,
            date(2024, 6, 1),
            Decimal("1"),
            holder=self.other,
            parent=self.valorize_created,
        )

    def action(self, pos_id, action_type, action_status, working_date, quantity=Decimal("10"), **kwargs):
        return ActionFactory.create(
            pos_id=pos_id,
            holder=kwargs.pop("holder", self.entity),
            industry=Industry.H2,
            type=action_type,
            status=action_status,
            working_date=working_date,
            quantity=quantity,
            material=None,
            site=None,
            **kwargs,
        )

    def ids(self, response):
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return {item["id"] for item in response.data["results"]}

    def test_or_keeps_each_pair_and_drops_the_cross_product(self):
        crossed = self.client.get(
            self.list_url,
            {
                **self.params,
                "type": [Action.VALORIZE, Action.TRANSFER],
                "status": [ActionStatus.CREATED, ActionStatus.ACCEPTED],
            },
        )
        combined = self.client.get(self.list_url, {**self.params, "combinations": self.pairs()})

        self.assertIn(self.valorize_accepted.id, self.ids(crossed))
        self.assertIn(self.transfer_created.id, self.ids(crossed))
        self.assertEqual(
            self.ids(combined),
            {
                self.valorize_created.id,
                self.valorize_created_other.id,
                self.exhausted.id,
                self.transfer_accepted.id,
                self.transfer_accepted_old.id,
            },
        )

    def test_each_combination_can_use_the_other_filters(self):
        available_or_accepted_in_2024 = self.client.get(
            self.list_url,
            {
                **self.params,
                "combinations": json.dumps(
                    [
                        {
                            "type": [Action.VALORIZE],
                            "status": [ActionStatus.CREATED],
                            "quantity_available": True,
                        },
                        {
                            "type": [Action.TRANSFER],
                            "status": [ActionStatus.ACCEPTED],
                            "year": ["2024"],
                        },
                    ]
                ),
            },
        )
        sent = self.client.get(
            self.list_url,
            {**self.params, "combinations": json.dumps([{"side": "sender"}])},
        )

        self.assertEqual(
            self.ids(available_or_accepted_in_2024),
            {self.valorize_created.id, self.valorize_created_other.id, self.transfer_accepted.id},
        )
        self.assertEqual(self.ids(sent), {self.issued.id})

    def test_counts_follow_the_combination_order(self):
        response = self.client.get(
            self.counts_url,
            {
                **self.params,
                "combinations": json.dumps(
                    [
                        {
                            "type": [Action.VALORIZE],
                            "status": [ActionStatus.CREATED],
                            "quantity_available": True,
                        },
                        {
                            "type": [Action.TRANSFER],
                            "status": [ActionStatus.ACCEPTED],
                            "year": ["2024"],
                        },
                    ]
                ),
            },
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["counts"], [2, 1])

    def test_a_row_in_two_combinations_is_listed_once_and_counted_twice(self):
        listing = self.client.get(
            self.list_url,
            {
                **self.params,
                "combinations": json.dumps(
                    [
                        {
                            "type": [Action.VALORIZE],
                            "status": [ActionStatus.CREATED],
                            "quantity_available": True,
                            "year": ["2024"],
                        },
                        {"type": [Action.VALORIZE], "status": [ActionStatus.CREATED], "year": ["2024"]},
                    ]
                ),
            },
        )
        counts = self.client.get(
            self.counts_url,
            {
                **self.params,
                "combinations": json.dumps(
                    [
                        {
                            "type": [Action.VALORIZE],
                            "status": [ActionStatus.CREATED],
                            "quantity_available": True,
                            "year": ["2024"],
                        },
                        {"type": [Action.VALORIZE], "status": [ActionStatus.CREATED], "year": ["2024"]},
                    ]
                ),
            },
        )

        self.assertEqual(
            self.ids(listing),
            {self.valorize_created.id, self.valorize_created_other.id, self.exhausted.id},
        )
        self.assertEqual(counts.status_code, status.HTTP_200_OK)
        self.assertEqual(counts.data["counts"], [2, 3])

    def test_invalid_combinations_are_rejected(self):
        invalid_json = self.client.get(self.list_url, {**self.params, "combinations": "nope"})
        unknown_filter = self.client.get(
            self.list_url,
            {**self.params, "combinations": json.dumps([{"search": "CERT"}])},
        )
        missing = self.client.get(self.counts_url, self.params)

        self.assertEqual(invalid_json.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(unknown_filter.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(missing.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("combinations", missing.data)

    def test_flat_filters_apply_after_the_combinations(self):
        listing = self.client.get(
            self.list_url,
            {**self.params, "type": Action.VALORIZE, "combinations": self.pairs()},
        )
        counts = self.client.get(
            self.counts_url,
            {**self.params, "year": 2020, "combinations": self.pairs()},
        )

        self.assertEqual(
            self.ids(listing),
            {self.valorize_created.id, self.valorize_created_other.id, self.exhausted.id},
        )
        self.assertEqual(counts.status_code, status.HTTP_200_OK)
        self.assertEqual(counts.data["counts"], [0, 1])

    def pairs(self):
        return json.dumps(
            [
                {"type": [Action.VALORIZE], "status": [ActionStatus.CREATED]},
                {"type": [Action.TRANSFER], "status": [ActionStatus.ACCEPTED]},
            ]
        )

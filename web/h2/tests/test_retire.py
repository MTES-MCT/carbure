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


class RetireCreateTest(TestCase):
    fixtures = ["json/countries.json"]

    def setUp(self):
        self.liable = Entity.objects.create(name="Redevable", entity_type=Entity.OPERATOR, is_tiruert_liable=True)
        setup_current_user(self, "liable@carbure.local", "Liable", "password", [(self.liable, "RW")])
        self.volume = ActionFactory(
            holder=self.liable,
            industry=Industry.H2,
            type=Action.TRANSFER,
            status=ActionStatus.ACCEPTED,
            quantity=Decimal("30.000"),
            material=None,
            site=None,
        )
        self.url = reverse("traceability-action-list")
        self.params = {"entity_id": self.liable.id, "industry": Industry.H2}

    def post(self, payload, entity=None):
        return self.client.post(
            self.url,
            data=json.dumps(payload),
            content_type="application/json",
            query_params={"entity_id": (entity or self.liable).id, "industry": Industry.H2},
        )

    def payload(self, **overrides):
        data = {
            "type": Action.RETIRE,
            "status": ActionStatus.ACCEPTED,
            "holder": self.liable.id,
            "parent": self.volume.id,
            "quantity": "10.000",
        }
        data.update(overrides)
        return data

    def test_retires_part_of_an_accepted_transfer(self):
        response = self.post(self.payload())

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        retired = Action.objects.get(pk=response.data["id"])
        self.assertEqual(retired.type, Action.RETIRE)
        self.assertEqual(retired.status, ActionStatus.ACCEPTED)
        self.assertEqual(retired.holder, self.liable)
        self.assertEqual(retired.parent, self.volume)
        self.assertEqual(retired.quantity, Decimal("10.000"))
        self.assertEqual(retired.working_date, date.today())
        self.assertEqual(retired.industry, Industry.H2)
        self.assertIsNone(retired.pos_id)
        self.assertIsNone(retired.material)
        self.assertEqual(Action.objects.get(pk=self.volume.id).quantity_available, Decimal("20.000"))

    def test_a_second_retirement_cannot_exceed_what_remains(self):
        first = self.post(self.payload(quantity="20.000"))
        self.assertEqual(first.status_code, status.HTTP_201_CREATED, first.data)

        second = self.post(self.payload(quantity="15.000"))
        self.assertEqual(second.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("quantity", second.data)

        exact = self.post(self.payload(quantity="10.000"))
        self.assertEqual(exact.status_code, status.HTTP_201_CREATED, exact.data)
        self.assertEqual(Action.objects.get(pk=self.volume.id).quantity_available, Decimal("0.000"))

    def test_a_pending_cession_reduces_what_can_be_retired(self):
        recipient = Entity.objects.create(name="Autre redevable", entity_type=Entity.OPERATOR, is_tiruert_liable=True)
        ActionFactory(
            holder=recipient,
            industry=Industry.H2,
            type=Action.TRANSFER,
            status=ActionStatus.PENDING,
            parent=self.volume,
            quantity=Decimal("20.000"),
            material=None,
            site=None,
        )

        refused = self.post(self.payload(quantity="15.000"))
        self.assertEqual(refused.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("quantity", refused.data)

        accepted = self.post(self.payload(quantity="10.000"))
        self.assertEqual(accepted.status_code, status.HTTP_201_CREATED, accepted.data)
        self.assertEqual(Action.objects.get(pk=self.volume.id).quantity_available, Decimal("0.000"))

    def test_refuses_a_quantity_that_is_not_strictly_positive(self):
        response = self.post(self.payload(quantity="0"))

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("quantity", response.data)
        self.assertFalse(Action.objects.filter(type=Action.RETIRE).exists())

    def test_refuses_a_quantity_above_the_volume_remainder(self):
        response = self.post(self.payload(quantity="30.001"))

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("quantity", response.data)
        self.assertFalse(Action.objects.filter(type=Action.RETIRE).exists())

    def test_refuses_a_parent_that_is_not_an_accepted_transfer(self):
        pending = ActionFactory(
            holder=self.liable,
            industry=Industry.H2,
            type=Action.TRANSFER,
            status=ActionStatus.PENDING,
            quantity=Decimal("30.000"),
            material=None,
            site=None,
        )

        response = self.post(self.payload(parent=pending.id))

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Action.objects.filter(type=Action.RETIRE).exists())

    def test_refuses_to_retire_a_retired_certificate(self):
        created = self.post(self.payload())
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.data)

        response = self.post(self.payload(parent=created.data["id"], quantity="1.000"))

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Action.objects.filter(type=Action.RETIRE).count(), 1)

    def test_refuses_a_holder_that_is_not_the_actor(self):
        other = Entity.objects.create(name="Autre redevable", entity_type=Entity.OPERATOR, is_tiruert_liable=True)

        response = self.post(self.payload(holder=other.id))

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Action.objects.filter(type=Action.RETIRE).exists())

    def test_another_liable_cannot_retire_a_volume_they_do_not_hold(self):
        other = Entity.objects.create(name="Autre redevable", entity_type=Entity.OPERATOR, is_tiruert_liable=True)
        setup_current_user(self, "other@carbure.local", "Other", "password", [(other, "RW")])

        response = self.post(self.payload(holder=other.id), entity=other)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Action.objects.filter(type=Action.RETIRE).exists())

    def test_a_station_cannot_retire(self):
        station = Entity.objects.create(name="Station", entity_type=Entity.HRS)
        setup_current_user(self, "station@carbure.local", "Station", "password", [(station, "RW")])

        response = self.post(self.payload(holder=station.id), entity=station)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Action.objects.filter(type=Action.RETIRE).exists())

    def test_a_read_only_liable_cannot_retire(self):
        setup_current_user(self, "reader@carbure.local", "Reader", "password", [(self.liable, "RO")])

        response = self.post(self.payload())

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(Action.objects.filter(type=Action.RETIRE).exists())

    def test_a_retired_certificate_cannot_change_status(self):
        created = self.post(self.payload())
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.data)

        response = self.client.post(
            reverse("traceability-action-status", args=[created.data["id"]]),
            {"status": ActionStatus.DELETED},
            content_type="application/json",
            query_params=self.params,
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Action.objects.get(pk=created.data["id"]).status, ActionStatus.ACCEPTED)

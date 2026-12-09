import json
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from rest_framework import status

from core.models import Entity
from core.tests_utils import setup_current_user
from traceability.factories import ActionFactory
from traceability.models import Action, ActionStatus, Industry


class LiableTransferDecisionTest(TestCase):
    fixtures = ["json/countries.json"]

    def setUp(self):
        self.sender = Entity.objects.create(name="Station", entity_type=Entity.HRS)
        self.recipient = Entity.objects.create(name="Redevable", entity_type=Entity.OPERATOR, is_tiruert_liable=True)
        parent = ActionFactory.create(
            holder=self.sender,
            industry=Industry.H2,
            type=Action.VALORIZE,
            status=ActionStatus.CREATED,
            material=None,
            site=None,
        )
        self.transfer = ActionFactory.create(
            holder=self.recipient,
            industry=Industry.H2,
            type=Action.TRANSFER,
            status=ActionStatus.PENDING,
            parent=parent,
            material=None,
            site=None,
        )
        self.url = reverse("traceability-action-status", args=[self.transfer.pk])

    def post(self, target, entity):
        return self.client.post(
            self.url,
            {"status": target},
            content_type="application/json",
            query_params={"entity_id": entity.pk, "industry": Industry.H2},
        )

    def test_liable_holder_can_accept(self):
        setup_current_user(self, "recipient@carbure.local", "Recipient", "password", [(self.recipient, "RW")])

        response = self.post(ActionStatus.ACCEPTED, self.recipient)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(Action.objects.get(pk=self.transfer.pk).status, ActionStatus.ACCEPTED)

    def test_liable_holder_can_reject(self):
        setup_current_user(self, "recipient@carbure.local", "Recipient", "password", [(self.recipient, "ADMIN")])

        response = self.post(ActionStatus.REJECTED, self.recipient)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(Action.objects.get(pk=self.transfer.pk).status, ActionStatus.REJECTED)

    def test_emitting_station_cannot_accept_or_reject(self):
        setup_current_user(self, "sender@carbure.local", "Sender", "password", [(self.sender, "RW")])

        for target in (ActionStatus.ACCEPTED, ActionStatus.REJECTED):
            with self.subTest(status=target):
                response = self.post(target, self.sender)

                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertEqual(Action.objects.get(pk=self.transfer.pk).status, ActionStatus.PENDING)

    def test_read_only_liable_holder_cannot_decide(self):
        setup_current_user(self, "reader@carbure.local", "Reader", "password", [(self.recipient, "RO")])

        response = self.post(ActionStatus.ACCEPTED, self.recipient)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(Action.objects.get(pk=self.transfer.pk).status, ActionStatus.PENDING)


class LiableTransferCreateTest(TestCase):
    fixtures = ["json/countries.json"]

    def setUp(self):
        self.liable = Entity.objects.create(name="Redevable", entity_type=Entity.OPERATOR, is_tiruert_liable=True)
        self.recipient = Entity.objects.create(name="Autre redevable", entity_type=Entity.OPERATOR, is_tiruert_liable=True)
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

    def post(self, payload):
        return self.client.post(
            self.url, data=json.dumps(payload), content_type="application/json", query_params=self.params
        )

    def payload(self, **overrides):
        data = {
            "type": Action.TRANSFER,
            "status": ActionStatus.PENDING,
            "holder": self.recipient.id,
            "parent": self.volume.id,
            "quantity": "10.000",
        }
        data.update(overrides)
        return data

    def test_cedes_part_of_an_accepted_transfer(self):
        response = self.post(self.payload())

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        transfer = Action.objects.get(pk=response.data["id"])
        self.assertEqual(transfer.type, Action.TRANSFER)
        self.assertEqual(transfer.status, ActionStatus.PENDING)
        self.assertEqual(transfer.holder, self.recipient)
        self.assertEqual(transfer.parent, self.volume)
        self.assertEqual(transfer.quantity, Decimal("10.000"))
        self.assertEqual(Action.objects.get(pk=self.volume.id).quantity_available, Decimal("20.000"))

    def test_refuses_a_transfer_to_itself(self):
        response = self.post(self.payload(holder=self.liable.id))

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Action.objects.filter(parent=self.volume).exists())

    def test_refuses_a_recipient_that_is_not_liable(self):
        other = Entity.objects.create(name="Autre", entity_type=Entity.OPERATOR, is_tiruert_liable=False)

        response = self.post(self.payload(holder=other.id))

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Action.objects.filter(parent=self.volume).exists())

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
        self.assertFalse(Action.objects.filter(parent=pending).exists())


class LiableTransferWriteBoundaryTest(TestCase):
    fixtures = ["json/countries.json"]

    def setUp(self):
        self.liable = Entity.objects.create(name="Redevable", entity_type=Entity.OPERATOR, is_tiruert_liable=True)
        setup_current_user(self, "liable@carbure.local", "Liable", "password", [(self.liable, "RW")])
        self.action = ActionFactory.create(
            holder=self.liable,
            industry=Industry.H2,
            type=Action.CONSUME,
            status=ActionStatus.PENDING,
            material=None,
            site=None,
        )
        self.params = {"entity_id": self.liable.id, "industry": Industry.H2}

    def test_import_and_delete_stay_reserved_to_the_station(self):
        listing = self.client.get(reverse("traceability-action-list"), self.params)
        destroy = self.client.delete(
            reverse("traceability-action-detail", args=[self.action.id]),
            query_params=self.params,
        )
        imported = self.client.post(reverse("traceability-action-import-actions"), query_params=self.params)

        self.assertEqual(listing.status_code, status.HTTP_200_OK)
        self.assertEqual(destroy.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(imported.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(Action.objects.filter(pk=self.action.pk).exists())

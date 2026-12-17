from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from rest_framework import status

from core.models import Entity
from core.tests_utils import setup_current_user
from traceability.factories import ActionFactory
from traceability.models import Action, ActionStatus, Industry


class ConfirmTransferRefusalTest(TestCase):
    fixtures = ["json/countries.json"]

    def setUp(self):
        self.station = Entity.objects.create(name="Station", entity_type=Entity.HRS)
        self.sender = Entity.objects.create(name="Emetteur", entity_type=Entity.OPERATOR, is_tiruert_liable=True)
        self.recipient = Entity.objects.create(name="Destinataire", entity_type=Entity.OPERATOR, is_tiruert_liable=True)
        self.certificate = ActionFactory.create(
            holder=self.station,
            industry=Industry.H2,
            type=Action.VALORIZE,
            status=ActionStatus.CREATED,
            quantity=Decimal("100.000"),
            material=None,
            site=None,
        )
        self.transfer = ActionFactory.create(
            holder=self.recipient,
            industry=Industry.H2,
            type=Action.TRANSFER,
            status=ActionStatus.REJECTED,
            parent=self.certificate,
            quantity=Decimal("40.000"),
            material=None,
            site=None,
        )
        self.url = reverse("traceability-action-status", args=[self.transfer.pk])

    def post(self, entity, target=ActionStatus.DELETED):
        return self.client.post(
            self.url,
            {"status": target},
            content_type="application/json",
            query_params={"entity_id": entity.pk, "industry": Industry.H2},
        )

    def test_emitting_station_confirms_and_releases_the_quantity(self):
        setup_current_user(self, "station@carbure.local", "Station", "password", [(self.station, "RW")])

        self.assertEqual(Action.objects.get(pk=self.certificate.pk).quantity_available, Decimal("60.000"))

        response = self.post(self.station)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(Action.objects.get(pk=self.transfer.pk).status, ActionStatus.DELETED)
        self.assertEqual(Action.objects.get(pk=self.certificate.pk).quantity_available, Decimal("100.000"))

    def test_liable_emitter_confirms_a_refused_transfer(self):
        volume = ActionFactory.create(
            holder=self.sender,
            industry=Industry.H2,
            type=Action.TRANSFER,
            status=ActionStatus.ACCEPTED,
            quantity=Decimal("30.000"),
            material=None,
            site=None,
        )
        refused = ActionFactory.create(
            holder=self.recipient,
            industry=Industry.H2,
            type=Action.TRANSFER,
            status=ActionStatus.REJECTED,
            parent=volume,
            quantity=Decimal("10.000"),
            material=None,
            site=None,
        )
        setup_current_user(self, "sender@carbure.local", "Sender", "password", [(self.sender, "RW")])

        response = self.client.post(
            reverse("traceability-action-status", args=[refused.pk]),
            {"status": ActionStatus.DELETED},
            content_type="application/json",
            query_params={"entity_id": self.sender.pk, "industry": Industry.H2},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(Action.objects.get(pk=refused.pk).status, ActionStatus.DELETED)
        self.assertEqual(Action.objects.get(pk=volume.pk).quantity_available, Decimal("30.000"))

    def test_recipient_cannot_confirm(self):
        setup_current_user(self, "recipient@carbure.local", "Recipient", "password", [(self.recipient, "RW")])

        response = self.post(self.recipient)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Action.objects.get(pk=self.transfer.pk).status, ActionStatus.REJECTED)
        self.assertEqual(Action.objects.get(pk=self.certificate.pk).quantity_available, Decimal("60.000"))

    def test_emitter_can_delete_a_pending_transfer(self):
        pending = ActionFactory.create(
            holder=self.recipient,
            industry=Industry.H2,
            type=Action.TRANSFER,
            status=ActionStatus.PENDING,
            parent=self.certificate,
            quantity=Decimal("10.000"),
            material=None,
            site=None,
        )
        setup_current_user(self, "station-pending@carbure.local", "Station", "password", [(self.station, "RW")])

        self.assertEqual(Action.objects.get(pk=self.certificate.pk).quantity_available, Decimal("50.000"))

        response = self.client.post(
            reverse("traceability-action-status", args=[pending.pk]),
            {"status": ActionStatus.DELETED},
            content_type="application/json",
            query_params={"entity_id": self.station.pk, "industry": Industry.H2},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(Action.objects.get(pk=pending.pk).status, ActionStatus.DELETED)
        self.assertEqual(Action.objects.get(pk=self.certificate.pk).quantity_available, Decimal("60.000"))

    def test_emitter_confirms_several_refusals_and_releases_the_quantity(self):
        second = ActionFactory.create(
            holder=self.recipient,
            industry=Industry.H2,
            type=Action.TRANSFER,
            status=ActionStatus.REJECTED,
            parent=self.certificate,
            quantity=Decimal("25.000"),
            material=None,
            site=None,
        )
        setup_current_user(self, "station-bulk@carbure.local", "Station", "password", [(self.station, "RW")])

        self.assertEqual(Action.objects.get(pk=self.certificate.pk).quantity_available, Decimal("35.000"))

        response = self.client.post(
            reverse("traceability-action-bulk-status"),
            {"status": ActionStatus.DELETED, "ids": [self.transfer.pk, second.pk]},
            content_type="application/json",
            query_params={"entity_id": self.station.pk, "industry": Industry.H2},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, {"status": ActionStatus.DELETED, "count": 2})
        self.assertEqual(Action.objects.get(pk=self.transfer.pk).status, ActionStatus.DELETED)
        self.assertEqual(Action.objects.get(pk=second.pk).status, ActionStatus.DELETED)
        self.assertEqual(Action.objects.get(pk=self.certificate.pk).quantity_available, Decimal("100.000"))

    def test_an_id_from_another_entity_writes_nothing(self):
        outsider = ActionFactory.create(
            holder=self.recipient,
            industry=Industry.H2,
            type=Action.TRANSFER,
            status=ActionStatus.REJECTED,
            quantity=Decimal("10.000"),
            material=None,
            site=None,
        )
        setup_current_user(self, "station-scope@carbure.local", "Station", "password", [(self.station, "RW")])

        response = self.client.post(
            reverse("traceability-action-bulk-status"),
            {"status": ActionStatus.DELETED, "ids": [self.transfer.pk, outsider.pk]},
            content_type="application/json",
            query_params={"entity_id": self.station.pk, "industry": Industry.H2},
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Action.objects.get(pk=self.transfer.pk).status, ActionStatus.REJECTED)
        self.assertEqual(Action.objects.get(pk=outsider.pk).status, ActionStatus.REJECTED)
        self.assertEqual(Action.objects.get(pk=self.certificate.pk).quantity_available, Decimal("60.000"))

    def test_read_only_emitter_cannot_confirm(self):
        setup_current_user(self, "reader@carbure.local", "Reader", "password", [(self.station, "RO")])

        response = self.post(self.station)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(Action.objects.get(pk=self.transfer.pk).status, ActionStatus.REJECTED)

from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from rest_framework import status

from core.models import Entity
from core.tests_utils import setup_current_user
from tiruert.factories import ElecOperationFactory
from tiruert.models import ElecOperation
from tiruert.views.elec_operation.elec_operation import ElecOperationViewSet


class ElecRejectActionMixinTest(TestCase):
    """Integration tests for RejectActionMixin.reject()."""

    @classmethod
    def setUpTestData(cls):
        cls.entity = Entity.objects.create(name="Elec Operator", entity_type=Entity.OPERATOR, has_elec=True)
        cls.other_entity = Entity.objects.create(name="Counterparty", entity_type=Entity.OPERATOR, has_elec=True)

    def setUp(self):
        setup_current_user(self, "user@carbure.local", "User", "password", [(self.entity, "ADMIN")])

    def test_reject_operation_sets_status_rejected(self):
        """POST /elec-operations/:id/reject/ should set status to REJECTED."""
        operation = ElecOperationFactory(
            type=ElecOperation.CESSION,
            status=ElecOperation.PENDING,
            debited_entity=self.other_entity,
            credited_entity=self.entity,
        )
        url = reverse("elec-operations-reject", kwargs={"pk": operation.id})

        response = self.client.post(url, query_params={"entity_id": self.entity.id})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "rejected"})
        operation.refresh_from_db()
        self.assertEqual(operation.status, ElecOperation.REJECTED)

    def test_reject_sender_is_forbidden(self):
        """Only the recipient can reject a pending cession."""
        operation = ElecOperationFactory(
            type=ElecOperation.CESSION,
            status=ElecOperation.PENDING,
            debited_entity=self.entity,
            credited_entity=self.other_entity,
        )

        response = self.client.post(
            reverse("elec-operations-reject", kwargs={"pk": operation.id}),
            query_params={"entity_id": self.entity.id},
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        operation.refresh_from_db()
        self.assertEqual(operation.status, ElecOperation.PENDING)

    def test_reject_non_pending_cession_is_forbidden_for_both_parties(self):
        """Neither party can reject a cession after it has been processed."""
        for operation_status, _ in ElecOperation.OPERATION_STATUSES:
            if operation_status == ElecOperation.PENDING:
                continue
            for is_recipient in (False, True):
                with self.subTest(status=operation_status, is_recipient=is_recipient):
                    operation = ElecOperationFactory(
                        type=ElecOperation.CESSION,
                        status=operation_status,
                        debited_entity=self.other_entity if is_recipient else self.entity,
                        credited_entity=self.entity if is_recipient else self.other_entity,
                    )

                    response = self.client.post(
                        reverse("elec-operations-reject", kwargs={"pk": operation.id}),
                        query_params={"entity_id": self.entity.id},
                    )

                    self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
                    operation.refresh_from_db()
                    self.assertEqual(operation.status, operation_status)

    def test_reject_non_cession_is_forbidden(self):
        """The rejection endpoint cannot cancel teneur or acquired CPO credits."""
        for operation_type in (ElecOperation.TENEUR, ElecOperation.ACQUISITION_FROM_CPO):
            with self.subTest(operation_type=operation_type):
                operation = ElecOperationFactory(
                    type=operation_type,
                    status=ElecOperation.PENDING,
                    credited_entity=self.entity,
                    debited_entity=self.entity if operation_type == ElecOperation.TENEUR else None,
                )

                response = self.client.post(
                    reverse("elec-operations-reject", kwargs={"pk": operation.id}),
                    query_params={"entity_id": self.entity.id},
                )

                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
                operation.refresh_from_db()
                self.assertEqual(operation.status, ElecOperation.PENDING)

    def test_stale_pending_operation_cannot_overwrite_processed_status(self):
        """A concurrent decision cannot be overwritten using a stale pending instance."""
        for action, processed_status, expected_response in (
            ("accept", ElecOperation.REJECTED, status.HTTP_400_BAD_REQUEST),
            ("reject", ElecOperation.ACCEPTED, status.HTTP_403_FORBIDDEN),
        ):
            with self.subTest(action=action):
                operation = ElecOperationFactory(
                    type=ElecOperation.CESSION,
                    status=ElecOperation.PENDING,
                    credited_entity=self.entity,
                    debited_entity=self.other_entity,
                )
                ElecOperation.objects.filter(pk=operation.pk).update(status=processed_status)
                with patch.object(ElecOperationViewSet, "get_object", return_value=operation):
                    response = self.client.post(
                        reverse(f"elec-operations-{action}", kwargs={"pk": operation.id}),
                        query_params={"entity_id": self.entity.id},
                    )

                self.assertEqual(response.status_code, expected_response)
                operation.refresh_from_db()
                self.assertEqual(operation.status, processed_status)

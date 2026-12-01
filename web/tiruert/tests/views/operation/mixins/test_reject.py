from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from rest_framework import status

from core.models import Entity
from core.tests_utils import setup_current_user
from tiruert.factories import OperationFactory
from tiruert.models import Operation
from tiruert.views.operation.operation import OperationViewSet


class RejectActionMixinTest(TestCase):
    """Integration tests for RejectActionMixin.reject() action."""

    fixtures = [
        "json/biofuels.json",
        "json/feedstock.json",
        "json/countries.json",
        "json/entities.json",
        "json/depots.json",
        "json/entities_sites.json",
    ]

    @classmethod
    def setUpTestData(cls):
        """Set up test data shared across all test methods."""
        # Get references from fixtures
        cls.entity = Entity.objects.filter(entity_type=Entity.OPERATOR).first()
        cls.other_entity = Entity.objects.filter(entity_type=Entity.OPERATOR).exclude(id=cls.entity.id).first()

    def setUp(self):
        """Set up test client for each test."""
        self.user = setup_current_user(
            self,
            "tester@carbure.local",
            "Tester",
            "password",
            [(self.entity, "ADMIN")],
        )
        self.base_params = {"entity_id": self.entity.id}

    def test_reject_operation_updates_status_to_rejected(self):
        """Test POST /operations/:id/reject/ changes operation status to REJECTED."""
        operation = OperationFactory(
            type=Operation.TRANSFERT,
            status=Operation.PENDING,
            debited_entity=self.other_entity,
            credited_entity=self.entity,
        )
        url = reverse("operations-reject", kwargs={"pk": operation.id})

        response = self.client.post(url, query_params=self.base_params)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "rejected"})

        operation.refresh_from_db()
        self.assertEqual(operation.status, Operation.REJECTED)

    def test_reject_sender_is_forbidden(self):
        """The sender cannot reject a pending transfer on behalf of its recipient."""
        operation = OperationFactory(
            type=Operation.TRANSFERT,
            status=Operation.PENDING,
            debited_entity=self.entity,
            credited_entity=self.other_entity,
        )

        response = self.client.post(reverse("operations-reject", kwargs={"pk": operation.id}), query_params=self.base_params)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        operation.refresh_from_db()
        self.assertEqual(operation.status, Operation.PENDING)

    def test_reject_teneur_is_forbidden(self):
        """Operations other than transfers cannot be rejected through the API."""
        operation = OperationFactory(
            type=Operation.TENEUR,
            status=Operation.PENDING,
            debited_entity=self.entity,
            credited_entity=self.other_entity,
        )
        url = reverse("operations-reject", kwargs={"pk": operation.id})

        response = self.client.post(url, query_params=self.base_params)

        self.assertEqual(response.status_code, 403)
        operation.refresh_from_db()
        self.assertEqual(operation.status, Operation.PENDING)

    def test_reject_non_pending_transfer_is_forbidden(self):
        """Transfers that are no longer pending cannot be rejected through the API."""
        operation = OperationFactory(
            type=Operation.TRANSFERT,
            status=Operation.ACCEPTED,
            debited_entity=self.other_entity,
            credited_entity=self.entity,
        )
        url = reverse("operations-reject", kwargs={"pk": operation.id})

        response = self.client.post(url, query_params=self.base_params)

        self.assertEqual(response.status_code, 403)
        operation.refresh_from_db()
        self.assertEqual(operation.status, Operation.ACCEPTED)

    def test_stale_pending_operation_cannot_overwrite_processed_status(self):
        """A concurrent decision cannot be overwritten using a stale pending instance."""
        for action, processed_status, expected_response in (
            ("accept", Operation.REJECTED, status.HTTP_400_BAD_REQUEST),
            ("reject", Operation.ACCEPTED, status.HTTP_403_FORBIDDEN),
        ):
            with self.subTest(action=action):
                operation = OperationFactory(
                    type=Operation.TRANSFERT,
                    status=Operation.PENDING,
                    credited_entity=self.entity,
                    debited_entity=self.other_entity,
                )
                Operation.objects.filter(pk=operation.pk).update(status=processed_status)
                with patch.object(OperationViewSet, "get_object", return_value=operation):
                    response = self.client.post(
                        reverse(f"operations-{action}", kwargs={"pk": operation.id}), query_params=self.base_params
                    )

                self.assertEqual(response.status_code, expected_response)
                operation.refresh_from_db()
                self.assertEqual(operation.status, processed_status)

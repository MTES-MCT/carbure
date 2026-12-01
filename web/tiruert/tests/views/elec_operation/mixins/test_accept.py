from django.test import TestCase
from django.urls import reverse
from rest_framework import status as http_status

from core.models import Entity, ExternalAdminRights, UserRights
from core.tests_utils import setup_current_user
from tiruert.factories import ElecOperationFactory
from tiruert.models import ElecOperation
from tiruert.views.elec_operation.mixins.accept import AcceptActionMixinErrors


class ElecAcceptActionMixinTest(TestCase):
    """Integration tests for AcceptActionMixin.accept()."""

    @classmethod
    def setUpTestData(cls):
        cls.entity = Entity.objects.create(name="Elec Operator", entity_type=Entity.OPERATOR, has_elec=True)
        cls.other_entity = Entity.objects.create(name="Counterparty", entity_type=Entity.OPERATOR, has_elec=True)

    def setUp(self):
        setup_current_user(self, "user@carbure.local", "User", "password", [(self.entity, "ADMIN")])

    def test_accept_pending_cession_sets_status_accepted(self):
        """POST /elec-operations/:id/accept/ should accept pending cesssion."""
        operation = ElecOperationFactory(
            type=ElecOperation.CESSION,
            status=ElecOperation.PENDING,
            debited_entity=self.other_entity,
            credited_entity=self.entity,
        )
        url = reverse("elec-operations-accept", kwargs={"pk": operation.id})

        response = self.client.post(url, query_params={"entity_id": self.entity.id})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "accepted"})
        operation.refresh_from_db()
        self.assertEqual(operation.status, ElecOperation.ACCEPTED)

    def test_accept_rejects_sender(self):
        """The sender cannot accept a cession on behalf of its recipient."""
        operation = ElecOperationFactory(
            type=ElecOperation.CESSION,
            status=ElecOperation.PENDING,
            debited_entity=self.entity,
            credited_entity=self.other_entity,
        )

        response = self.client.post(
            reverse("elec-operations-accept", kwargs={"pk": operation.id}),
            query_params={"entity_id": self.entity.id},
        )

        self.assertEqual(response.status_code, http_status.HTTP_403_FORBIDDEN)
        operation.refresh_from_db()
        self.assertEqual(operation.status, ElecOperation.PENDING)

    def test_accept_rejects_non_pending_statuses(self):
        """Only PENDING operations can be accepted."""
        forbidden_statuses = [
            ElecOperation.ACCEPTED,
            ElecOperation.REJECTED,
            ElecOperation.CANCELED,
            ElecOperation.DECLARED,
        ]

        for status in forbidden_statuses:
            with self.subTest(status=status):
                operation = ElecOperationFactory(
                    type=ElecOperation.CESSION,
                    status=status,
                    debited_entity=self.other_entity,
                    credited_entity=self.entity,
                )
                url = reverse("elec-operations-accept", kwargs={"pk": operation.id})

                response = self.client.post(url, query_params={"entity_id": self.entity.id})

                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json(), {"error": AcceptActionMixinErrors.OPERATION_ALREADY_ACCEPTED_VALIDATED})
                operation.refresh_from_db()
                self.assertEqual(operation.status, status)

    def test_accept_rejects_disallowed_operation_types(self):
        """Accept should return 400 for non-cession operations."""
        operation = ElecOperationFactory.create_teneur(self.entity, status=ElecOperation.PENDING, quantity=10)
        url = reverse("elec-operations-accept", kwargs={"pk": operation.id})

        response = self.client.post(url, query_params={"entity_id": self.entity.id})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"error": AcceptActionMixinErrors.OPERATION_TYPE_NOT_ALLOWED})
        operation.refresh_from_db()
        self.assertEqual(operation.status, ElecOperation.PENDING)


class ElecDeclareTeneurActionMixinTest(TestCase):
    """Integration tests for AcceptActionMixin.declare_teneur()."""

    @classmethod
    def setUpTestData(cls):
        cls.entity = Entity.objects.create(
            name="Elec Operator", entity_type=Entity.OPERATOR, has_elec=True, accise_number="ACC001"
        )
        cls.other_entity = Entity.objects.create(
            name="Other Operator", entity_type=Entity.OPERATOR, has_elec=True, accise_number="ACC002"
        )

    def setUp(self):
        self.user = setup_current_user(self, "user@carbure.local", "User", "password", [(self.entity, "ADMIN")])

    def test_declare_teneur_rejects_read_only_user(self):
        """A read-only user cannot declare pending operations."""
        UserRights.objects.filter(user=self.user, entity=self.entity).update(role=UserRights.RO)
        operation = ElecOperationFactory.create_teneur(self.entity, status=ElecOperation.PENDING, quantity=10)

        response = self.client.post(reverse("elec-operations-declare-teneur"), query_params={"entity_id": self.entity.id})

        operation.refresh_from_db()
        self.assertEqual(response.status_code, http_status.HTTP_403_FORBIDDEN)
        self.assertEqual(operation.status, ElecOperation.PENDING)

    def test_declare_teneur_allows_read_write_user(self):
        """A user with write rights can declare pending operations."""
        UserRights.objects.filter(user=self.user, entity=self.entity).update(role=UserRights.RW)
        operation = ElecOperationFactory.create_teneur(self.entity, status=ElecOperation.PENDING, quantity=10)

        response = self.client.post(reverse("elec-operations-declare-teneur"), query_params={"entity_id": self.entity.id})

        operation.refresh_from_db()
        self.assertEqual(response.status_code, http_status.HTTP_200_OK)
        self.assertEqual(operation.status, ElecOperation.DECLARED)

    def test_declare_teneur_requires_mac_for_traders_and_producers(self):
        """Write access must not bypass the existing MAC requirement."""
        UserRights.objects.filter(user=self.user, entity=self.entity).update(role=UserRights.RW)
        for entity_type in (Entity.TRADER, Entity.PRODUCER):
            with self.subTest(entity_type=entity_type):
                self.entity.entity_type = entity_type
                self.entity.has_mac = False
                self.entity.save(update_fields=["entity_type", "has_mac"])
                operation = ElecOperationFactory.create_teneur(self.entity, status=ElecOperation.PENDING, quantity=10)

                response = self.client.post(
                    reverse("elec-operations-declare-teneur"), query_params={"entity_id": self.entity.id}
                )
                operation.refresh_from_db()
                self.assertEqual(response.status_code, http_status.HTTP_403_FORBIDDEN)
                self.assertEqual(operation.status, ElecOperation.PENDING)

                self.entity.has_mac = True
                self.entity.save(update_fields=["has_mac"])
                response = self.client.post(
                    reverse("elec-operations-declare-teneur"), query_params={"entity_id": self.entity.id}
                )
                operation.refresh_from_db()
                self.assertEqual(response.status_code, http_status.HTTP_200_OK)
                self.assertEqual(operation.status, ElecOperation.DECLARED)

    def test_declare_teneur_rejects_administrations(self):
        self.user.is_staff = True
        self.user.save(update_fields=["is_staff"])
        internal = Entity.objects.create(name="Internal admin", entity_type=Entity.ADMIN)
        external = Entity.objects.create(name="National admin", entity_type=Entity.EXTERNAL_ADMIN)
        ExternalAdminRights.objects.create(entity=external, right=ExternalAdminRights.DGDDI_NATIONAL)
        for admin in (internal, external):
            for role in (UserRights.RW, UserRights.ADMIN):
                with self.subTest(entity_type=admin.entity_type, role=role):
                    UserRights.objects.update_or_create(user=self.user, entity=admin, defaults={"role": role})
                    operation = ElecOperationFactory.create_teneur(self.entity, status=ElecOperation.PENDING, quantity=10)
                    response = self.client.post(
                        reverse("elec-operations-declare-teneur"),
                        query_params={"entity_id": admin.id, "selected_entity_id": self.entity.id},
                    )

                    operation.refresh_from_db()
                    self.assertEqual(response.status_code, http_status.HTTP_403_FORBIDDEN)
                    self.assertEqual(operation.status, ElecOperation.PENDING)

    def test_declare_teneur_rejects_another_selected_entity(self):
        operation = ElecOperationFactory.create_teneur(self.other_entity, status=ElecOperation.PENDING, quantity=10)

        response = self.client.post(
            reverse("elec-operations-declare-teneur"),
            query_params={"entity_id": self.entity.id, "selected_entity_id": self.other_entity.id},
        )

        operation.refresh_from_db()
        self.assertEqual(response.status_code, http_status.HTTP_403_FORBIDDEN)
        self.assertEqual(operation.status, ElecOperation.PENDING)

    def test_declare_teneur_updates_only_pending_operations(self):
        """POST /elec-operations/teneur/declare/ should declare pending teneur for the entity."""
        op1 = ElecOperationFactory.create_teneur(self.entity, status=ElecOperation.PENDING, quantity=10)
        op2 = ElecOperationFactory.create_teneur(self.entity, status=ElecOperation.PENDING, quantity=20)
        op3 = ElecOperationFactory.create_teneur(self.entity, status=ElecOperation.DECLARED, quantity=30)
        other = ElecOperationFactory.create_teneur(self.other_entity, status=ElecOperation.PENDING, quantity=40)

        url = reverse("elec-operations-declare-teneur")

        response = self.client.post(url, query_params={"entity_id": self.entity.id})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "declared"})

        op1.refresh_from_db()
        op2.refresh_from_db()
        op3.refresh_from_db()
        other.refresh_from_db()

        self.assertEqual(op1.status, ElecOperation.DECLARED)
        self.assertEqual(op2.status, ElecOperation.DECLARED)
        self.assertEqual(op3.status, ElecOperation.DECLARED)
        self.assertEqual(other.status, ElecOperation.PENDING)

    def test_declare_teneur_returns_error_when_nothing_to_declare(self):
        """Should return 400 when there are no pending teneur operations."""
        ElecOperationFactory.create_teneur(self.entity, status=ElecOperation.DECLARED, quantity=10)
        url = reverse("elec-operations-declare-teneur")

        response = self.client.post(url, query_params={"entity_id": self.entity.id})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"error": AcceptActionMixinErrors.NOTHING_TO_DECLARE})

    def test_declare_teneur_rejects_conflicting_form_entity(self):
        """A form entity must not authorize declaring another entity's operations."""
        operation = ElecOperationFactory.create_teneur(self.other_entity, status=ElecOperation.PENDING, quantity=10)

        response = self.client.post(
            reverse("elec-operations-declare-teneur"),
            data={"entity_id": self.entity.id},
            query_params={"entity_id": self.other_entity.id},
        )

        operation.refresh_from_db()
        self.assertEqual(operation.status, ElecOperation.PENDING)
        self.assertIn(response.status_code, [http_status.HTTP_400_BAD_REQUEST, http_status.HTTP_403_FORBIDDEN])

    def test_declare_teneur_without_query_entity_does_not_declare_other_entity(self):
        """A form-only entity must not leave the operation queryset unscoped."""
        operation = ElecOperationFactory.create_teneur(self.other_entity, status=ElecOperation.PENDING, quantity=10)

        response = self.client.post(reverse("elec-operations-declare-teneur"), data={"entity_id": self.entity.id})

        operation.refresh_from_db()
        self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
        self.assertEqual(operation.status, ElecOperation.PENDING)

    def test_declare_teneur_without_query_entity_does_not_declare_authorized_entity(self):
        """A form-only request cannot declare even the authorized entity's operations."""
        operation = ElecOperationFactory.create_teneur(self.entity, status=ElecOperation.PENDING, quantity=10)
        other = ElecOperationFactory.create_teneur(self.other_entity, status=ElecOperation.PENDING, quantity=10)

        response = self.client.post(reverse("elec-operations-declare-teneur"), data={"entity_id": self.entity.id})

        operation.refresh_from_db()
        other.refresh_from_db()
        self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
        self.assertEqual(operation.status, ElecOperation.PENDING)
        self.assertEqual(other.status, ElecOperation.PENDING)

    def test_declare_teneur_rejects_conflicting_repeated_query_entities(self):
        """Repeated query identifiers must not allow an ambiguous entity selection."""
        operation = ElecOperationFactory.create_teneur(self.entity, status=ElecOperation.PENDING, quantity=10)

        response = self.client.post(
            reverse("elec-operations-declare-teneur"),
            data={"entity_id": self.entity.id},
            query_params={"entity_id": [self.other_entity.id, self.entity.id]},
        )

        operation.refresh_from_db()
        self.assertEqual(operation.status, ElecOperation.PENDING)
        self.assertIn(response.status_code, [http_status.HTTP_400_BAD_REQUEST, http_status.HTTP_403_FORBIDDEN])

    def test_declare_teneur_json_entity_does_not_override_query(self):
        """The query entity, not the ignored JSON field, determines the declaration."""
        operation = ElecOperationFactory.create_teneur(self.entity, status=ElecOperation.PENDING, quantity=10)
        other = ElecOperationFactory.create_teneur(self.other_entity, status=ElecOperation.PENDING, quantity=10)
        response = self.client.post(
            reverse("elec-operations-declare-teneur"),
            data={"entity_id": self.other_entity.id},
            content_type="application/json",
            query_params={"entity_id": self.entity.id},
        )

        operation.refresh_from_db()
        other.refresh_from_db()
        self.assertEqual(response.status_code, http_status.HTTP_200_OK)
        self.assertEqual(operation.status, ElecOperation.DECLARED)
        self.assertEqual(other.status, ElecOperation.PENDING)

    def test_declare_teneur_rejects_empty_or_invalid_query_entity(self):
        """A valid form entity must not bypass validation of the query entity."""
        self.client.raise_request_exception = False

        for entity_id in ["", "not-an-id"]:
            with self.subTest(entity_id=entity_id):
                operation = ElecOperationFactory.create_teneur(self.other_entity, status=ElecOperation.PENDING, quantity=10)
                response = self.client.post(
                    reverse("elec-operations-declare-teneur"),
                    data={"entity_id": self.entity.id},
                    query_params={"entity_id": entity_id},
                )

                operation.refresh_from_db()
                self.assertEqual(operation.status, ElecOperation.PENDING)
                self.assertIn(response.status_code, [http_status.HTTP_400_BAD_REQUEST, http_status.HTTP_403_FORBIDDEN])

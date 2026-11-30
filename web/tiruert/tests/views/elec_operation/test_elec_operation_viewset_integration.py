from datetime import datetime, timezone
from io import BytesIO
from unittest.mock import patch

import openpyxl
from django.test import TestCase
from django.urls import reverse

from core.models import Entity, UserRights
from core.tests_utils import setup_current_user
from tiruert.models import ElecOperation


class ElecOperationViewSetIntegrationTest(TestCase):
    """Integration tests for ElecOperationViewSet covering view-only rules."""

    @classmethod
    def setUpTestData(cls):
        cls.entity = Entity.objects.create(
            name="Elec Operator",
            entity_type=Entity.OPERATOR,
            has_elec=True,
            accise_number="FR123456",
        )
        cls.counterparty = Entity.objects.create(name="Counterparty", entity_type=Entity.OPERATOR, has_elec=True)
        cls.other_entity = Entity.objects.create(name="Other Operator", entity_type=Entity.OPERATOR, has_elec=True)

        # Credit operation (will be shown as ACQUISITION for the entity)
        cls.credit_operation = ElecOperation.objects.create(
            type=ElecOperation.CESSION,
            status=ElecOperation.ACCEPTED,
            quantity=500,
            credited_entity=cls.entity,
            debited_entity=cls.counterparty,
        )
        # Debit operation
        cls.debit_operation = ElecOperation.objects.create(
            type=ElecOperation.CESSION,
            status=ElecOperation.PENDING,
            quantity=100,
            debited_entity=cls.entity,
            credited_entity=cls.counterparty,
        )
        # Pending teneur
        cls.teneur_operation = ElecOperation.objects.create(
            type=ElecOperation.TENEUR,
            status=ElecOperation.PENDING,
            quantity=50,
            debited_entity=cls.entity,
        )
        # Operation for another entity (should be excluded by filters)
        cls.other_entity_operation = ElecOperation.objects.create(
            type=ElecOperation.CESSION,
            status=ElecOperation.ACCEPTED,
            quantity=999,
            credited_entity=cls.other_entity,
            debited_entity=cls.counterparty,
        )

    def setUp(self):
        self.user = setup_current_user(self, "user@carbure.local", "User", "password", [(self.entity, "ADMIN")])

    def test_partial_update_requires_write_rights(self):
        """Only users with write rights can update an operation."""
        url = reverse("elec-operations-detail", kwargs={"pk": self.teneur_operation.id})
        for role, expected_status in ((UserRights.RO, 403), (UserRights.RW, 200), (UserRights.ADMIN, 200)):
            with self.subTest(role=role):
                UserRights.objects.filter(user=self.user, entity=self.entity).update(role=role)
                self.teneur_operation.quantity = 50
                self.teneur_operation.save(update_fields=["quantity"])

                response = self.client.patch(
                    url,
                    data={"quantity": 60},
                    content_type="application/json",
                    query_params={"entity_id": self.entity.id},
                )

                self.teneur_operation.refresh_from_db()
                self.assertEqual(response.status_code, expected_status)
                self.assertEqual(self.teneur_operation.quantity, 50 if role == UserRights.RO else 60)

    def test_partial_update_allows_producer_without_mac_with_write_rights(self):
        """A producer with write rights can update an operation without a MAC."""
        self.entity.entity_type = Entity.PRODUCER
        self.entity.has_mac = False
        self.entity.save(update_fields=["entity_type", "has_mac"])
        url = reverse("elec-operations-detail", kwargs={"pk": self.teneur_operation.id})

        response = self.client.patch(
            url,
            data={"quantity": 60},
            content_type="application/json",
            query_params={"entity_id": self.entity.id},
        )

        self.teneur_operation.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.teneur_operation.quantity, 60)

    def test_partial_update_rejects_administration(self):
        """An administration cannot update another entity's operation."""
        admin = Entity.objects.create(name="Admin", entity_type=Entity.ADMIN)
        UserRights.objects.create(user=self.user, entity=admin, role=UserRights.ADMIN)
        self.user.is_staff = True
        self.user.save(update_fields=["is_staff"])

        response = self.client.patch(
            reverse("elec-operations-detail", kwargs={"pk": self.teneur_operation.id}),
            data={"quantity": 60},
            content_type="application/json",
            query_params={"entity_id": admin.id, "selected_entity_id": self.entity.id},
        )

        self.teneur_operation.refresh_from_db()
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.teneur_operation.quantity, 50)

    def test_detail_action_requires_query_entity_even_with_form_entity(self):
        """A form entity alone cannot authorize an action requiring a query entity."""
        response = self.client.post(
            reverse("elec-operations-accept", kwargs={"pk": self.debit_operation.id}),
            data={"entity_id": self.entity.id},
        )
        self.debit_operation.refresh_from_db()
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.debit_operation.status, ElecOperation.PENDING)

    def test_filters_reject_invalid_filterset_data(self):
        """The filters endpoint rejects invalid filter values."""
        response = self.client.get(
            reverse("elec-operations-filters"),
            {"entity_id": self.entity.id, "filter": "status", "date_to": "invalid"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("date_to", response.data)

    def test_balance_rejects_invalid_filterset_data(self):
        """The balance endpoint rejects invalid filter values."""
        response = self.client.get(reverse("elec-operations-balance"), {"entity_id": self.entity.id, "date_to": "invalid"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("date_to", response.data)

    def test_selected_entity_requires_admin(self):
        """Non-administrators cannot select another entity for lists or filters."""
        query = {"entity_id": self.entity.id, "selected_entity_id": self.other_entity.id}
        for url in (reverse("elec-operations-list"), reverse("elec-operations-filters")):
            with self.subTest(url=url):
                response = self.client.get(url, {**query, "filter": "status"})
                self.assertEqual(response.status_code, 403)

    def test_admin_selected_entity_filters_list_and_filter_options(self):
        """An administration can filter operations and options by a selected entity."""
        admin = Entity.objects.create(name="Admin", entity_type=Entity.ADMIN)
        UserRights.objects.create(user=self.user, entity=admin, role=UserRights.ADMIN)
        self.user.is_staff = True
        self.user.save(update_fields=["is_staff"])
        query = {"entity_id": admin.id, "selected_entity_id": self.other_entity.id}

        response = self.client.get(reverse("elec-operations-list"), query)
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["id"] for item in response.data["results"]], [self.other_entity_operation.id])

        response = self.client.get(reverse("elec-operations-filters"), {**query, "filter": "status"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [ElecOperation.ACCEPTED])

    @patch("tiruert.serializers.elec_operation.ElecOperationService.perform_checks_before_create")
    def test_create_form_only_stays_scoped_to_authorized_entity(self, _checks):
        """Create does not use a FilterSet; its serializer still enforces the debited entity."""
        payload = {"entity_id": self.entity.id, "type": ElecOperation.TENEUR, "quantity": 10}
        response = self.client.post(reverse("elec-operations-list"), {**payload, "debited_entity": self.other_entity.id})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(ElecOperation.objects.filter(debited_entity=self.other_entity, type=ElecOperation.TENEUR).exists())
        response = self.client.post(reverse("elec-operations-list"), {**payload, "debited_entity": self.entity.id})
        self.assertEqual(response.status_code, 201)
        self.assertTrue(ElecOperation.objects.filter(debited_entity=self.entity, quantity=10).exists())

    def test_destroy_allows_pending_cession(self):
        """DELETE /elec-operations/:id/ should delete allowed operations."""
        operation = ElecOperation.objects.create(
            type=ElecOperation.CESSION,
            status=ElecOperation.PENDING,
            quantity=10.0,
            debited_entity=self.entity,
            credited_entity=self.counterparty,
        )
        url = reverse("elec-operations-detail", kwargs={"pk": operation.id})

        response = self.client.delete(url, query_params={"entity_id": self.entity.id})

        self.assertEqual(response.status_code, 204)
        self.assertFalse(ElecOperation.objects.filter(id=operation.id).exists())

    def test_destroy_rejects_disallowed_type(self):
        """DELETE should return 403 for disallowed operation types."""
        operation = ElecOperation.objects.create(
            type=ElecOperation.ACQUISITION_FROM_CPO,
            status=ElecOperation.PENDING,
            quantity=10.0,
            credited_entity=self.entity,
        )
        url = reverse("elec-operations-detail", kwargs={"pk": operation.id})

        response = self.client.delete(url, query_params={"entity_id": self.entity.id})

        self.assertEqual(response.status_code, 403)
        self.assertTrue(ElecOperation.objects.filter(id=operation.id).exists())

    def test_destroy_rejects_disallowed_status(self):
        """DELETE should return 403 when status is not deletable."""
        operation = ElecOperation.objects.create(
            type=ElecOperation.CESSION,
            status=ElecOperation.ACCEPTED,
            quantity=10.0,
            debited_entity=self.entity,
            credited_entity=self.counterparty,
        )
        url = reverse("elec-operations-detail", kwargs={"pk": operation.id})

        response = self.client.delete(url, query_params={"entity_id": self.entity.id})

        self.assertEqual(response.status_code, 403)
        self.assertTrue(ElecOperation.objects.filter(id=operation.id).exists())

    def test_list_filters_by_years(self):
        """GET /elec-operations/ should filter operations by creation year."""
        old_operation = ElecOperation.objects.create(
            type=ElecOperation.CESSION,
            status=ElecOperation.ACCEPTED,
            quantity=10.0,
            credited_entity=self.entity,
            debited_entity=self.counterparty,
        )
        recent_operation = ElecOperation.objects.create(
            type=ElecOperation.CESSION,
            status=ElecOperation.ACCEPTED,
            quantity=20.0,
            credited_entity=self.entity,
            debited_entity=self.counterparty,
        )
        ElecOperation.objects.filter(id=old_operation.id).update(created_at=datetime(2024, 1, 15, tzinfo=timezone.utc))
        ElecOperation.objects.filter(id=recent_operation.id).update(created_at=datetime(2025, 1, 15, tzinfo=timezone.utc))

        url = reverse("elec-operations-list")
        response = self.client.get(url, query_params={"entity_id": self.entity.id, "years": 2024})

        self.assertEqual(response.status_code, 200)
        ids = {operation["id"] for operation in response.data["results"]}
        self.assertIn(old_operation.id, ids)
        self.assertNotIn(recent_operation.id, ids)

    def test_export_operations_to_excel_uses_filters_and_ignores_pagination(self):
        """The Excel export applies filters but is not limited by pagination."""
        url = reverse("elec-operations-export-operations-to-excel")
        response = self.client.get(
            url,
            query_params={
                "entity_id": self.entity.id,
                "status": ElecOperation.ACCEPTED,
                "page": 99,
                "page_size": 1,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/vnd.ms-excel")
        self.assertIn("tiruert_elec_operations_", response["Content-Disposition"])

        workbook = openpyxl.load_workbook(BytesIO(response.content), read_only=True)
        rows = list(workbook.active.iter_rows(values_only=True))

        self.assertEqual(
            rows[0],
            (
                "Statut",
                "Date de création",
                "Type Opération",
                "Expéditeur",
                "Destinataire",
                "Quantité (MJ)",
                "Tonnes CO2 eq. évitées",
            ),
        )
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][0], ElecOperation.ACCEPTED)
        self.assertEqual(rows[1][2], ElecOperation.ACQUISITION)
        self.assertEqual(rows[1][3], self.counterparty.name)
        self.assertEqual(rows[1][4], self.entity.name)
        self.assertEqual(rows[1][5], self.credit_operation.quantity)

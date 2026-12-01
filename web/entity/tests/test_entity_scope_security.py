from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django_otp.plugins.otp_email.models import EmailDevice
from rest_framework import status

from core.models import CarbureNotification, Entity, ExternalAdminRights, UserRights, UserRightsRequests
from entity.factories.entity import EntityFactory

test_middleware = list(settings.MIDDLEWARE)
if "django_otp.middleware.OTPMiddleware" not in test_middleware:
    auth_index = test_middleware.index("django.contrib.auth.middleware.AuthenticationMiddleware")
    test_middleware.insert(auth_index + 1, "django_otp.middleware.OTPMiddleware")


@override_settings(MIDDLEWARE=test_middleware)
class EntityScopeSecurityTest(TestCase):
    fixtures = ["json/countries.json"]

    def setUp(self):
        self.user = get_user_model().objects.create_user(
            email="scope-admin@example.com", name="Scope admin", password="testpassword123"
        )
        self.target_user = get_user_model().objects.create_user(
            email="scope-target@example.com", name="Target", password="testpassword123"
        )
        self.company_a = EntityFactory.create(name="Company A", entity_type=Entity.TRADER)
        self.company_b = EntityFactory.create(name="Company B", entity_type=Entity.TRADER)
        self.h2_admin = EntityFactory.create(name="H2 admin A", entity_type=Entity.EXTERNAL_ADMIN)
        self.other_admin = EntityFactory.create(name="Admin B", entity_type=Entity.ADMIN)
        ExternalAdminRights.objects.create(entity=self.h2_admin, right=ExternalAdminRights.H2)
        UserRights.objects.create(user=self.user, entity=self.company_a, role=UserRights.ADMIN)
        UserRights.objects.create(user=self.user, entity=self.h2_admin, role=UserRights.ADMIN)

        response = self.client.post(reverse("auth-login"), {"username": self.user.email, "password": "testpassword123"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        response = self.client.get(reverse("auth-request-otp"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        device = EmailDevice.objects.get(user=self.user, name="email")
        response = self.client.post(reverse("auth-verify-otp"), {"otp_token": device.token})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        mail.outbox.clear()

    def test_change_role_rejects_conflicting_entity_ids(self):
        """A company administrator cannot change another company's user rights."""
        right = UserRights.objects.create(user=self.target_user, entity=self.company_b, role=UserRights.RO)
        right_request = UserRightsRequests.objects.create(
            user=self.target_user, entity=self.company_b, role=UserRights.RO, status="ACCEPTED"
        )
        self.assertFalse(UserRights.objects.filter(user=self.user, entity=self.company_b).exists())
        url = reverse("api-entity-users-change-role")
        data = {"email": self.target_user.email, "role": UserRights.ADMIN}

        direct = self.client.post(
            url, {**data, "entity_id": self.company_b.pk}, query_params={"entity_id": self.company_b.pk}
        )
        self.assertEqual(direct.status_code, status.HTTP_403_FORBIDDEN)
        response = self.client.post(
            url, {**data, "entity_id": self.company_a.pk}, query_params={"entity_id": self.company_b.pk}
        )

        right.refresh_from_db()
        right_request.refresh_from_db()
        with self.subTest("response"):
            self.assertIn(response.status_code, [status.HTTP_400_BAD_REQUEST, status.HTTP_403_FORBIDDEN])
        with self.subTest("user right"):
            self.assertEqual(right.role, UserRights.RO)
        with self.subTest("rights request"):
            self.assertEqual(right_request.role, UserRights.RO)
            self.assertEqual(right_request.status, "ACCEPTED")

    def test_change_role_allows_authorized_company(self):
        """A company administrator can change a user's role in that company."""
        right = UserRights.objects.create(user=self.target_user, entity=self.company_a, role=UserRights.RO)
        right_request = UserRightsRequests.objects.create(
            user=self.target_user, entity=self.company_a, role=UserRights.RO, status="ACCEPTED"
        )
        response = self.client.post(
            reverse("api-entity-users-change-role"),
            {"entity_id": self.company_a.pk, "email": self.target_user.email, "role": UserRights.RW},
            query_params={"entity_id": self.company_a.pk},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        right.refresh_from_db()
        right_request.refresh_from_db()
        self.assertEqual(right.role, UserRights.RW)
        self.assertEqual(right_request.role, UserRights.RW)

    def test_enable_entity_rejects_conflicting_admin_ids(self):
        """An H2 administrator cannot enable a company as another admin entity."""
        company = EntityFactory.create(name="Disabled producer", entity_type=Entity.PRODUCER, is_enabled=False)
        right_request = UserRightsRequests.objects.create(
            user=self.target_user, entity=company, role=UserRights.ADMIN, status="PENDING"
        )
        self.assertFalse(UserRights.objects.filter(user=self.user, entity=self.other_admin).exists())
        url = reverse("entity-admin-enable", kwargs={"id": company.pk})

        direct = self.client.post(url, {"entity_id": self.other_admin.pk}, query_params={"entity_id": self.other_admin.pk})
        self.assertEqual(direct.status_code, status.HTTP_403_FORBIDDEN)
        response = self.client.post(url, {"entity_id": self.h2_admin.pk}, query_params={"entity_id": self.other_admin.pk})

        company.refresh_from_db()
        right_request.refresh_from_db()
        with self.subTest("response"):
            self.assertIn(response.status_code, [status.HTTP_400_BAD_REQUEST, status.HTTP_403_FORBIDDEN])
        with self.subTest("company"):
            self.assertFalse(company.is_enabled)
        with self.subTest("rights request"):
            self.assertEqual(right_request.status, "PENDING")
        with self.subTest("user rights"):
            self.assertFalse(UserRights.objects.filter(user=self.target_user, entity=company).exists())
        with self.subTest("email"):
            self.assertEqual(len(mail.outbox), 0)

    def test_enable_entity_allows_authorized_h2_admin(self):
        """An H2 administrator can enable an HRS and grant the requested admin right."""
        company = EntityFactory.create(name="Disabled HRS", entity_type=Entity.HRS, is_enabled=False)
        right_request = UserRightsRequests.objects.create(
            user=self.target_user, entity=company, role=UserRights.ADMIN, status="PENDING"
        )
        response = self.client.post(
            reverse("entity-admin-enable", kwargs={"id": company.pk}),
            {"entity_id": self.h2_admin.pk},
            query_params={"entity_id": self.h2_admin.pk},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        company.refresh_from_db()
        right_request.refresh_from_db()
        self.assertTrue(company.is_enabled)
        self.assertEqual(right_request.status, "ACCEPTED")
        self.assertTrue(UserRights.objects.filter(user=self.target_user, entity=company, role=UserRights.ADMIN).exists())
        self.assertEqual(len(mail.outbox), 1)

    def test_enable_entity_rejects_h2_admin_for_non_hrs_entity(self):
        """An H2 administrator cannot enable entities outside the HRS perimeter."""
        company = EntityFactory.create(name="Disabled producer", entity_type=Entity.PRODUCER, is_enabled=False)
        right_request = UserRightsRequests.objects.create(
            user=self.target_user, entity=company, role=UserRights.ADMIN, status="PENDING"
        )

        response = self.client.post(
            reverse("entity-admin-enable", kwargs={"id": company.pk}),
            {"entity_id": self.h2_admin.pk},
            query_params={"entity_id": self.h2_admin.pk},
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        company.refresh_from_db()
        right_request.refresh_from_db()
        self.assertFalse(company.is_enabled)
        self.assertEqual(right_request.status, "PENDING")
        self.assertFalse(UserRights.objects.filter(user=self.target_user, entity=company).exists())
        self.assertEqual(len(mail.outbox), 0)

    def test_ack_rejects_notification_for_another_entity_without_query_entity(self):
        """A form entity cannot acknowledge another entity's notification."""
        notification = CarbureNotification.objects.create(
            dest=self.company_b,
            type=CarbureNotification.CORRECTION_REQUEST,
        )

        response = self.client.post(
            reverse("api-entity-notifications-ack"),
            {"entity_id": self.company_a.pk, "notification_ids": [notification.pk]},
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        notification.refresh_from_db()
        self.assertFalse(notification.acked)

    def test_ack_allows_notification_for_request_entity(self):
        """An authorized entity can acknowledge its own notifications without a query entity."""
        notification = CarbureNotification.objects.create(
            dest=self.company_a,
            type=CarbureNotification.CORRECTION_REQUEST,
        )

        response = self.client.post(
            reverse("api-entity-notifications-ack"),
            {"entity_id": self.company_a.pk, "notification_ids": [notification.pk]},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        notification.refresh_from_db()
        self.assertTrue(notification.acked)

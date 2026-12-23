from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import connection, transaction
from django.test import TestCase, skipUnlessDBFeature
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from core.models import Entity, EntityAutoJoinPermission, ExternalAdminRights, UserRights, UserRightsRequests
from core.tests_utils import setup_current_user
from entity.factories.entity import EntityFactory
from user.services.request_access import eligible_user_ids, lock_auto_join_permission


class UserTest(TestCase):
    """Test account settings and the standard entity access request flow."""

    fixtures = [
        "json/biofuels.json",
        "json/feedstock.json",
        "json/countries.json",
        "json/depots.json",
        "json/entities.json",
    ]

    def setUp(self):
        """Create a staff user connected to an administration entity."""
        self.admin = Entity.objects.filter(entity_type=Entity.ADMIN)[0]
        self.user = setup_current_user(
            self,
            "admin@carbure.local",
            "Tester",
            "gogogo",
            [(self.admin, "RW")],
            is_staff=True,
        )

    def test_get_settings(self):
        """Return rights, email, and access requests in account settings."""
        response = self.client.get(reverse("user"))
        # api works

        assert response.status_code == 200
        data = response.json()
        assert "rights" in data
        assert "email" in data
        assert "requests" in data

    def test_entity_access_request(self):
        """Create a pending request when a regular user asks for entity access."""
        producer, _ = Entity.objects.update_or_create(name="Le Super Producteur 1", entity_type="Producteur")
        # admin
        User = get_user_model()
        user_admin = User.objects.create_user(email="tester@carbure.local", name="Requestor", password="gogogo")
        UserRights.objects.update_or_create(user=user_admin, entity=producer, defaults={"role": UserRights.ADMIN})

        # requester
        setup_current_user(self, "tester-requesting@carbure.local", "Tester", "gogogo", [])

        # get settings - 0 pending requests
        url = "user"
        response = self.client.get(reverse(url))
        assert response.status_code == 200
        data = response.json()
        assert "requests" in data
        prev_len = len(data["requests"])

        # request access
        postdata = {"entity_id": producer.id, "comment": "", "role": "RO"}
        response = self.client.post(reverse("user-request-access"), postdata)
        assert response.status_code == 200

        # get settings - 1 pending request
        response = self.client.get(reverse(url))
        assert response.status_code == 200
        data = response.json()
        new_len = len(data["requests"])
        assert prev_len + 1 == new_len


class AutomaticEntityAccessTest(TestCase):
    """Test automatic access grants based on external administration rights."""

    def setUp(self):
        """Create an external administrator, eligible targets, and BIOMETHANE mappings."""
        self.admin = EntityFactory.create(name="Source administration", entity_type=Entity.EXTERNAL_ADMIN)
        self.producer = EntityFactory.create(name="Biomethane producer", entity_type=Entity.BIOMETHANE_PRODUCER)
        self.provider = EntityFactory.create(name="Biomethane provider", entity_type=Entity.BIOMETHANE_PROVIDER)
        self.biofuel_producer = EntityFactory.create(name="Biofuel producer", entity_type=Entity.PRODUCER)
        self.user = setup_current_user(
            self, "external-admin@carbure.local", "External admin", "password", [(self.admin, UserRights.RW)]
        )
        self.external_right = ExternalAdminRights.objects.create(entity=self.admin, right=ExternalAdminRights.BIOMETHANE)
        self.permission = EntityAutoJoinPermission.objects.create(
            external_admin_right=ExternalAdminRights.BIOMETHANE, entity_type=Entity.BIOMETHANE_PRODUCER
        )
        EntityAutoJoinPermission.objects.create(
            external_admin_right=ExternalAdminRights.BIOMETHANE, entity_type=Entity.BIOMETHANE_PROVIDER
        )

    def request_access(self, entity, role=UserRights.RO):
        """Submit an access request for the given entity and role."""
        return self.client.post(reverse("user-request-access"), {"entity_id": entity.pk, "role": role})

    @patch("user.views.request_access.send_mail")
    def test_allowed_types_and_roles_are_accepted_immediately(self, send_mail):
        """Accept each configured target type and requested role for non-RO source roles."""
        for source_role, _ in UserRights.ROLES:
            if source_role == UserRights.RO:
                continue
            UserRights.objects.filter(user=self.user, entity=self.admin).update(role=source_role)
            for entity in (self.producer, self.provider):
                for target_role, _ in UserRights.ROLES:
                    with self.subTest(source_role=source_role, entity=entity.entity_type, target_role=target_role):
                        response = self.request_access(entity, target_role)
                        self.assertEqual(response.status_code, 200)
                        self.assertEqual(UserRights.objects.get(user=self.user, entity=entity).role, target_role)
                        request = UserRightsRequests.objects.get(user=self.user, entity=entity)
                        self.assertEqual((request.status, request.role), ("ACCEPTED", target_role))
        send_mail.assert_not_called()

    @patch("user.views.request_access.send_mail")
    def test_read_only_membership_requires_approval_for_each_requested_role(self, send_mail):
        """Keep requests pending when the source administration membership is read-only."""
        UserRights.objects.filter(user=self.user, entity=self.admin).update(role=UserRights.RO)
        for target_role, _ in UserRights.ROLES:
            with self.subTest(target_role=target_role):
                target = EntityFactory.create(entity_type=Entity.BIOMETHANE_PRODUCER)
                self.assertEqual(self.request_access(target, target_role).status_code, 200)
                self.assertFalse(UserRights.objects.filter(user=self.user, entity=target).exists())
                request = UserRightsRequests.objects.get(user=self.user, entity=target)
                self.assertEqual((request.status, request.role), ("PENDING", target_role))
        self.assertEqual(send_mail.call_count, len(UserRights.ROLES))

    @patch("user.views.request_access.send_mail")
    def test_read_only_source_cannot_contribute_rights_to_another_membership(self, send_mail):
        """Only use external rights from administrations with a non-RO membership."""
        UserRights.objects.filter(user=self.user, entity=self.admin).update(role=UserRights.RO)
        other_admin = EntityFactory.create(entity_type=Entity.EXTERNAL_ADMIN)
        UserRights.objects.create(user=self.user, entity=other_admin, role=UserRights.RW)
        ExternalAdminRights.objects.create(entity=other_admin, right=ExternalAdminRights.H2)

        self.assertEqual(self.request_access(self.producer).status_code, 200)
        self.assertFalse(UserRights.objects.filter(user=self.user, entity=self.producer).exists())
        self.assertEqual(UserRightsRequests.objects.get(user=self.user, entity=self.producer).status, "PENDING")
        send_mail.assert_called_once()

    @patch("user.views.request_access.send_mail")
    def test_unrelated_type_uses_normal_request(self, send_mail):
        """Keep requests for unconfigured target types pending and notify administrators."""
        response = self.request_access(self.biofuel_producer)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(UserRights.objects.filter(user=self.user, entity=self.biofuel_producer).exists())
        self.assertEqual(UserRightsRequests.objects.get(user=self.user, entity=self.biofuel_producer).status, "PENDING")
        send_mail.assert_called_once()

    @patch("user.views.request_access.send_mail")
    def test_removing_permission_preserves_existing_access_and_prevents_future_auto_acceptance(self, send_mail):
        """Preserve prior grants but stop automatic access after removing a type mapping."""
        self.assertEqual(self.request_access(self.producer, UserRights.ADMIN).status_code, 200)
        self.permission.delete()
        other_producer = EntityFactory.create(entity_type=Entity.BIOMETHANE_PRODUCER)
        self.assertEqual(self.request_access(other_producer).status_code, 200)
        self.assertEqual(UserRights.objects.get(user=self.user, entity=self.producer).role, UserRights.ADMIN)
        self.assertEqual(UserRightsRequests.objects.get(user=self.user, entity=self.producer).status, "ACCEPTED")
        self.assertFalse(UserRights.objects.filter(user=self.user, entity=other_producer).exists())
        self.assertEqual(UserRightsRequests.objects.get(user=self.user, entity=other_producer).status, "PENDING")
        send_mail.assert_called_once()

    @patch("user.views.request_access.send_mail")
    def test_removing_membership_preserves_existing_access(self, send_mail):
        """Preserve existing grants while requiring approval after leaving the administration."""
        self.assertEqual(self.request_access(self.producer).status_code, 200)
        UserRights.objects.filter(user=self.user, entity=self.admin).delete()
        self.assertEqual(self.request_access(self.provider).status_code, 200)
        self.assertTrue(UserRights.objects.filter(user=self.user, entity=self.producer).exists())
        self.assertFalse(UserRights.objects.filter(user=self.user, entity=self.provider).exists())
        self.assertEqual(UserRightsRequests.objects.get(user=self.user, entity=self.provider).status, "PENDING")
        send_mail.assert_called_once()

    @patch("user.views.request_access.send_mail")
    def test_expired_membership_does_not_allow_automatic_access(self, send_mail):
        """Require manual approval when the user's administration membership has expired."""
        UserRights.objects.filter(user=self.user, entity=self.admin).update(
            expiration_date=timezone.now() - timedelta(seconds=1)
        )
        self.assertEqual(self.request_access(self.producer).status_code, 200)
        self.assertFalse(UserRights.objects.filter(user=self.user, entity=self.producer).exists())
        self.assertEqual(UserRightsRequests.objects.get(user=self.user, entity=self.producer).status, "PENDING")
        send_mail.assert_called_once()

    @patch("user.views.request_access.send_mail")
    def test_permission_requires_membership_of_its_administration(self, send_mail):
        """Require membership in an administration carrying the mapped external right."""
        UserRights.objects.filter(user=self.user, entity=self.admin).delete()
        other_admin = EntityFactory.create(entity_type=Entity.EXTERNAL_ADMIN)
        UserRights.objects.create(user=self.user, entity=other_admin, role=UserRights.ADMIN)
        ExternalAdminRights.objects.create(entity=other_admin, right=ExternalAdminRights.H2)
        self.assertEqual(self.request_access(self.producer).status_code, 200)
        self.assertFalse(UserRights.objects.filter(user=self.user, entity=self.producer).exists())
        self.assertEqual(UserRightsRequests.objects.get(user=self.user, entity=self.producer).status, "PENDING")
        send_mail.assert_called_once()

    @patch("user.views.request_access.send_mail")
    def test_ordinary_entity_cannot_be_a_permission_source(self, send_mail):
        """Do not treat rights attached to a non-administration entity as a source."""
        UserRights.objects.filter(user=self.user, entity=self.admin).delete()
        ExternalAdminRights.objects.create(entity=self.biofuel_producer, right=ExternalAdminRights.BIOMETHANE)
        UserRights.objects.create(user=self.user, entity=self.biofuel_producer, role=UserRights.ADMIN)
        self.assertEqual(self.request_access(self.producer).status_code, 200)
        self.assertFalse(UserRights.objects.filter(user=self.user, entity=self.producer).exists())
        self.assertEqual(UserRightsRequests.objects.get(user=self.user, entity=self.producer).status, "PENDING")
        send_mail.assert_called_once()

    @patch("user.views.request_access.send_mail")
    def test_admin_target_cannot_be_automatically_joined(self, send_mail):
        """Never automatically grant access to administrative target entities."""
        target = EntityFactory.create(entity_type=Entity.EXTERNAL_ADMIN)
        EntityAutoJoinPermission.objects.create(
            external_admin_right=ExternalAdminRights.BIOMETHANE, entity_type=Entity.EXTERNAL_ADMIN
        )
        self.assertEqual(self.request_access(target).status_code, 200)
        self.assertFalse(UserRights.objects.filter(user=self.user, entity=target).exists())
        self.assertEqual(UserRightsRequests.objects.get(user=self.user, entity=target).status, "PENDING")
        send_mail.assert_called_once()

    @patch("user.views.request_access.send_mail")
    def test_another_valid_source_can_authorize_access(self, send_mail):
        """Allow another administration's mapped right to authorize the target type."""
        other_admin = EntityFactory.create(entity_type=Entity.EXTERNAL_ADMIN)
        UserRights.objects.create(user=self.user, entity=other_admin, role=UserRights.RW)
        ExternalAdminRights.objects.create(entity=other_admin, right=ExternalAdminRights.H2)
        EntityAutoJoinPermission.objects.create(
            external_admin_right=ExternalAdminRights.H2, entity_type=Entity.BIOMETHANE_PRODUCER
        )
        self.external_right.delete()
        self.assertEqual(self.request_access(self.producer).status_code, 200)
        self.assertTrue(UserRights.objects.filter(user=self.user, entity=self.producer).exists())
        send_mail.assert_not_called()

    @patch("user.views.request_access.send_mail")
    def test_external_admin_rights_are_combined_across_entities(self, send_mail):
        """Combine mapped rights held through multiple external administration entities."""
        other_admin = EntityFactory.create(name="Other external administration", entity_type=Entity.EXTERNAL_ADMIN)
        UserRights.objects.create(user=self.user, entity=other_admin, role=UserRights.RW)
        ExternalAdminRights.objects.create(entity=other_admin, right=ExternalAdminRights.H2)
        EntityAutoJoinPermission.objects.create(external_admin_right=ExternalAdminRights.H2, entity_type=Entity.PRODUCER)

        self.assertEqual(self.request_access(self.producer).status_code, 200)
        self.assertEqual(self.request_access(self.biofuel_producer).status_code, 200)
        self.assertTrue(UserRights.objects.filter(user=self.user, entity=self.producer).exists())
        self.assertTrue(UserRights.objects.filter(user=self.user, entity=self.biofuel_producer).exists())
        send_mail.assert_not_called()

    @patch("user.views.request_access.send_mail")
    def test_same_right_grants_access_to_members_of_distinct_administrations(self, send_mail):
        """Apply a mapped right to members of any entity that holds that right."""
        other_admin = EntityFactory.create(entity_type=Entity.EXTERNAL_ADMIN)
        UserRights.objects.filter(user=self.user, entity=self.admin).delete()
        UserRights.objects.create(user=self.user, entity=other_admin, role=UserRights.RW)
        ExternalAdminRights.objects.create(entity=other_admin, right=ExternalAdminRights.BIOMETHANE)

        self.assertEqual(self.request_access(self.producer).status_code, 200)
        self.assertTrue(UserRights.objects.filter(user=self.user, entity=self.producer).exists())
        send_mail.assert_not_called()

    @patch("user.views.request_access.send_mail")
    def test_removing_external_right_preserves_access_and_stops_future_auto_acceptance(self, send_mail):
        """Keep prior grants but stop automatic access after removing the source right."""
        self.assertEqual(self.request_access(self.producer).status_code, 200)
        self.external_right.delete()
        self.assertEqual(self.request_access(self.provider).status_code, 200)
        self.assertTrue(UserRights.objects.filter(user=self.user, entity=self.producer).exists())
        self.assertFalse(UserRights.objects.filter(user=self.user, entity=self.provider).exists())
        self.assertEqual(UserRightsRequests.objects.get(user=self.user, entity=self.provider).status, "PENDING")
        send_mail.assert_called_once()

    def test_invalid_role_is_rejected_without_writes(self):
        """Reject unknown roles without creating rights or an access request."""
        response = self.request_access(self.producer, "INVALID")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(UserRights.objects.filter(user=self.user, entity=self.producer).exists())
        self.assertFalse(UserRightsRequests.objects.filter(user=self.user, entity=self.producer).exists())

    @patch("user.views.request_access.send_mail")
    def test_staff_retains_immediate_access(self, send_mail):
        """Preserve staff's immediate access regardless of external administration role."""
        UserRights.objects.filter(user=self.user, entity=self.admin).update(role=UserRights.RO)
        self.user.is_staff = True
        self.user.save(update_fields=["is_staff"])
        for target in (self.producer, self.biofuel_producer):
            with self.subTest(target=target.entity_type):
                self.assertEqual(self.request_access(target, UserRights.RW).status_code, 200)
                self.assertEqual(UserRights.objects.get(user=self.user, entity=target).role, UserRights.RW)
                self.assertEqual(UserRightsRequests.objects.get(user=self.user, entity=target).status, "ACCEPTED")
        send_mail.assert_not_called()

    def test_unverified_user_is_rejected(self):
        """Reject access requests from users without a verified session."""
        with patch.object(get_user_model(), "is_verified", return_value=False):
            response = self.request_access(self.producer)
        self.assertEqual(response.status_code, 403)
        self.assertFalse(UserRights.objects.filter(user=self.user, entity=self.producer).exists())

    def test_eligible_user_ids_filters_administration_memberships(self):
        """Find only users with a valid membership in an administration with a mapped right."""
        now = timezone.now()
        User = get_user_model()
        users = {
            name: User.objects.create_user(email=f"{name}@carbure.local", name=name, password="password")
            for name in ("future", "expired", "boundary", "read-only", "closed", "ordinary", "wrong-right", "invalid-right")
        }
        UserRights.objects.create(
            user=users["future"], entity=self.admin, role=UserRights.AUDITOR, expiration_date=now + timedelta(seconds=1)
        )
        UserRights.objects.create(
            user=users["expired"], entity=self.admin, role=UserRights.RW, expiration_date=now - timedelta(seconds=1)
        )
        UserRights.objects.create(user=users["boundary"], entity=self.admin, role=UserRights.RW, expiration_date=now)
        UserRights.objects.create(user=users["read-only"], entity=self.admin, role=UserRights.RO)

        closed_admin = EntityFactory.create(name="Closed administration", entity_type=Entity.EXTERNAL_ADMIN, closed_at=now)
        ExternalAdminRights.objects.create(entity=closed_admin, right=ExternalAdminRights.BIOMETHANE)
        UserRights.objects.create(user=users["closed"], entity=closed_admin, role=UserRights.RW)
        ExternalAdminRights.objects.create(entity=self.biofuel_producer, right=ExternalAdminRights.BIOMETHANE)
        UserRights.objects.create(user=users["ordinary"], entity=self.biofuel_producer, role=UserRights.RW)

        other_admin = EntityFactory.create(name="Other administration", entity_type=Entity.EXTERNAL_ADMIN)
        ExternalAdminRights.objects.create(entity=other_admin, right=ExternalAdminRights.H2)
        UserRights.objects.create(user=users["wrong-right"], entity=other_admin, role=UserRights.RW)
        UserRights.objects.create(user=users["read-only"], entity=other_admin, role=UserRights.RW)

        invalid_admin = EntityFactory.create(name="Invalid administration", entity_type=Entity.EXTERNAL_ADMIN)
        ExternalAdminRights.objects.create(entity=invalid_admin, right="INVALID")
        EntityAutoJoinPermission.objects.create(external_admin_right="INVALID", entity_type=self.producer.entity_type)
        UserRights.objects.create(user=users["invalid-right"], entity=invalid_admin, role=UserRights.RW)

        second_admin = EntityFactory.create(name="Second administration", entity_type=Entity.EXTERNAL_ADMIN)
        ExternalAdminRights.objects.create(entity=second_admin, right=ExternalAdminRights.BIOMETHANE)
        UserRights.objects.create(user=self.user, entity=second_admin, role=UserRights.RW)

        expected = {self.user.pk, users["future"].pk}
        with patch("user.services.request_access.timezone.now", return_value=now):
            with self.assertNumQueries(1):
                actual = list(eligible_user_ids(self.producer))
            self.assertCountEqual(actual, expected)

    def test_eligible_user_ids_requires_allowed_target_and_mapping(self):
        """Ignore disallowed target types and revoke eligibility when their mapping is removed."""
        target = EntityFactory.create(entity_type=Entity.EXTERNAL_ADMIN)
        EntityAutoJoinPermission.objects.create(
            external_admin_right=ExternalAdminRights.BIOMETHANE, entity_type=target.entity_type
        )
        self.assertFalse(eligible_user_ids(target).filter(user_id=self.user.pk).exists())

        self.permission.delete()
        self.assertFalse(eligible_user_ids(self.producer).exists())

    @skipUnlessDBFeature("has_select_for_update")
    def test_auto_join_permission_locks_sources_in_order(self):
        """Lock memberships, external rights and mappings before granting access."""
        with transaction.atomic(), CaptureQueriesContext(connection) as queries:
            self.assertTrue(lock_auto_join_permission(self.user, self.producer))

        self.assertEqual(len(queries), 3)
        for query, model in zip(queries, (UserRights, ExternalAdminRights, EntityAutoJoinPermission)):
            self.assertIn(model._meta.db_table, query["sql"])
            self.assertIn("FOR UPDATE", query["sql"].upper())

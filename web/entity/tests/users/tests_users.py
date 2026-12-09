import re

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse

from auth.tokens import account_activation_token
from core.models import Entity, EntityAutoJoinPermission, ExternalAdminRights, UserRights, UserRightsRequests
from core.tests_utils import setup_current_user
from entity.factories.entity import EntityFactory


class Endpoint:
    change_user_role = reverse("api-entity-users-change-role")
    invite_user = reverse("api-entity-users-invite-user")
    accept_user = reverse("api-entity-users-accept-user")


User = get_user_model()


class EntityUserTest(TestCase):
    fixtures = [
        "json/biofuels.json",
        "json/feedstock.json",
        "json/countries.json",
        "json/depots.json",
        "json/entities.json",
        "json/entities_sites.json",
    ]

    def setUp(self):
        self.admin = Entity.objects.filter(entity_type=Entity.ADMIN)[0]

        self.user = setup_current_user(self, "tester@carbure.local", "Tester", "gogogo", [(self.admin, "ADMIN")], True)

        user_model = get_user_model()
        self.user2 = user_model.objects.create_user(
            email="testuser2@toto.com", name="Le Super Testeur 2", password="totopouet"
        )

        self.entity1, _ = Entity.objects.update_or_create(name="Le Super Producteur 1", entity_type="Producteur")
        UserRights.objects.update_or_create(user=self.user, entity=self.entity1, defaults={"role": UserRights.ADMIN})

        self.trader = Entity.objects.create(name="Test entity", entity_type=Entity.TRADER)
        UserRights.objects.update_or_create(user=self.user, entity=self.trader, defaults={"role": UserRights.ADMIN})

    def test_revoke_access(self):
        # try invite/revoke as non-admin
        right = UserRights.objects.get(entity=self.entity1, user=self.user)
        right.role = UserRights.RO
        right.save()

        url = reverse("api-entity-users-revoke-access")
        response = self.client.post(
            f"{url}?entity_id={self.entity1.id}", {"entity_id": self.entity1.id, "email": self.user2.email}
        )
        self.assertEqual(response.status_code, 403)

    def test_change_user_role_missing_params(self):
        res = self.client.post(
            f"{Endpoint.change_user_role}?entity_id={self.trader.id}",
            {"email": self.user.email, "entity_id": self.trader.id},
        )
        self.assertEqual(res.status_code, 400)
        data = res.json()
        self.assertIsNotNone(data["role"])

    def test_change_user_role_missing_user(self):
        res = self.client.post(
            f"{Endpoint.change_user_role}?entity_id={self.trader.id}",
            {
                "email": "missing@carbure.test",
                "entity_id": self.trader.id,
                "role": "RW",
            },
        )
        self.assertEqual(res.status_code, 400)
        data = res.json()
        self.assertIsNotNone(data["email"])

    def test_change_user_role_no_prior_rights(self):
        other_user = User.objects.create(email="other@carbure.test", name="Other", password="other")
        res = self.client.post(
            f"{Endpoint.change_user_role}?entity_id={self.trader.id}",
            {"email": other_user.email, "entity_id": self.trader.id, "role": "RW"},
        )
        self.assertEqual(res.status_code, 400)
        data = res.json()
        self.assertEqual(data["message"], "NO_PRIOR_RIGHTS")

    def test_change_user_role_ok(self):
        user_right = UserRights.objects.get(user=self.user, entity=self.trader)
        self.assertEqual(user_right.role, "ADMIN")
        res = self.client.post(
            f"{Endpoint.change_user_role}?entity_id={self.trader.id}",
            {"email": self.user.email, "entity_id": self.trader.id, "role": "RW"},
        )
        self.assertEqual(res.status_code, 200)
        user_right = UserRights.objects.get(user=self.user, entity=self.trader)
        self.assertEqual(user_right.role, "RW")

    def test_invite_user_new_user_success(self):
        params = {
            "entity_id": self.entity1.id,
            "email": "newuser@carbure.local",
            "role": UserRights.ADMIN,
        }
        res = self.client.post(f"{Endpoint.invite_user}?entity_id={self.entity1.id}", params)
        self.assertEqual(res.status_code, 200)
        new_user = User.objects.get(email="newuser@carbure.local")
        self.assertIsNotNone(new_user)
        self.assertFalse(new_user.has_usable_password())
        self.assertIn("/auth/join?", mail.outbox[0].body)
        self.assertIn("Le Super Producteur 1", mail.outbox[0].body)
        self.assertEqual(
            UserRightsRequests.objects.filter(
                user_id=new_user.id, entity_id=self.entity1.id, role=UserRights.ADMIN, status="ACCEPTED"
            ).count(),
            1,
        )
        self.assertEqual(
            UserRights.objects.filter(user_id=new_user.id, entity_id=self.entity1.id, role=UserRights.ADMIN).count(),
            1,
        )

    def test_invite_user_missing_params(self):
        params = {
            "entity_id": self.entity1.id,
            "email": "newuser@carbure.local",
        }
        res = self.client.post(f"{Endpoint.invite_user}?entity_id={self.entity1.id}", params)
        self.assertEqual(res.status_code, 400)
        data = res.json()
        self.assertIsNotNone(data["role"])

    def test_invite_user_bad_email(self):
        params = {
            "entity_id": self.entity1.id,
            "email": "newuser@carbure",
            "role": UserRights.ADMIN,
        }
        res = self.client.post(f"{Endpoint.invite_user}?entity_id={self.entity1.id}", params)
        self.assertEqual(res.status_code, 400)
        data = res.json()
        self.assertIsNotNone(data["email"])

    def test_invite_user_already_granted(self):
        params = {
            "entity_id": self.entity1.id,
            "email": self.user.email,
            "role": UserRights.RW,
        }
        res = self.client.post(f"{Endpoint.invite_user}?entity_id={self.entity1.id}", params)
        self.assertEqual(res.status_code, 400)
        data = res.json()
        self.assertEqual(data["message"], "ACCESS_ALREADY_GIVEN")

    def test_invite_user_existing_user_success(self):
        params = {
            "entity_id": self.entity1.id,
            "email": self.user2.email,
            "role": UserRights.ADMIN,
        }
        res = self.client.post(f"{Endpoint.invite_user}?entity_id={self.entity1.id}", params)
        self.assertEqual(res.status_code, 200)
        new_user = User.objects.get(email=self.user2.email)
        self.assertIsNotNone(new_user)
        self.assertEqual(
            UserRightsRequests.objects.filter(
                user_id=new_user.id, entity_id=self.entity1.id, role=UserRights.ADMIN, status="ACCEPTED"
            ).count(),
            1,
        )
        self.assertEqual(
            UserRights.objects.filter(user_id=new_user.id, entity_id=self.entity1.id, role=UserRights.ADMIN).count(),
            1,
        )

    def test_second_invite_of_pending_user_keeps_the_first_link(self):
        res = self.client.post(
            f"{Endpoint.invite_user}?entity_id={self.entity1.id}",
            {"email": "pending@carbure.local", "role": UserRights.RO},
        )
        self.assertEqual(res.status_code, 200)
        pending = User.objects.get(email="pending@carbure.local")
        token = re.search(r"token=([^&\s]+)", mail.outbox[0].body).group(1)

        res = self.client.post(
            f"{Endpoint.invite_user}?entity_id={self.trader.id}",
            {"email": "pending@carbure.local", "role": UserRights.RW},
        )

        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        pending.refresh_from_db()
        self.assertTrue(account_activation_token.check_token(pending, token))
        self.assertTrue(UserRights.objects.filter(user=pending, entity=self.trader, role=UserRights.RW).exists())

    def test_grant_access(self):
        right_request = UserRightsRequests.objects.create(user=self.user2, entity=self.trader, role=UserRights.ADMIN)

        response = self.client.post(f"{Endpoint.accept_user}?entity_id={self.admin.pk}", {"request_id": right_request.id})
        self.assertEqual(response.status_code, 403)

        response = self.client.post(f"{Endpoint.accept_user}?entity_id={self.trader.pk}", {"request_id": right_request.id})
        self.assertEqual(response.status_code, 200)


class EntityRightsRequestsVisibilityTest(TestCase):
    def setUp(self):
        self.entity = EntityFactory.create(entity_type=Entity.BIOMETHANE_PRODUCER)
        self.administration = EntityFactory.create(entity_type=Entity.EXTERNAL_ADMIN)
        ExternalAdminRights.objects.create(entity=self.administration, right=ExternalAdminRights.BIOMETHANE)
        EntityAutoJoinPermission.objects.create(
            external_admin_right=ExternalAdminRights.BIOMETHANE, entity_type=self.entity.entity_type
        )
        self.normal = setup_current_user(
            self, "normal@carbure.local", "Normal", "password", [(self.entity, UserRights.ADMIN)]
        )
        self.eligible = User.objects.create_user(email="eligible@carbure.local", name="Eligible", password="password")
        self.staff = User.objects.create_user(email="staff@carbure.local", name="Staff", password="password", is_staff=True)
        self.superuser = User.objects.create_user(
            email="superuser@carbure.local", name="Superuser", password="password", is_superuser=True
        )
        self.pending_eligible = User.objects.create_user(
            email="pending-eligible@carbure.local", name="Pending eligible", password="password"
        )
        self.pending_normal = User.objects.create_user(
            email="pending-normal@carbure.local", name="Pending normal", password="password"
        )
        UserRights.objects.create(user=self.eligible, entity=self.administration, role=UserRights.RW)
        UserRights.objects.create(user=self.pending_eligible, entity=self.administration, role=UserRights.RW)
        for user in (self.eligible, self.staff, self.superuser):
            UserRights.objects.create(user=user, entity=self.entity, role=UserRights.ADMIN)
            UserRightsRequests.objects.create(user=user, entity=self.entity, status="ACCEPTED")
        for user in (self.pending_eligible, self.pending_normal):
            UserRightsRequests.objects.create(user=user, entity=self.entity, status="PENDING")

    def get_visible_emails(self, viewer):
        self.client.force_login(viewer)
        response = self.client.get(reverse("api-entity-users-entity-rights-requests"), {"entity_id": self.entity.pk})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        return (
            {right["email"] for right in data["rights"]},
            {request["user"]["email"] for request in data["requests"]},
        )

    def test_normal_user_cannot_see_eligible_or_staff_users(self):
        """Hide both rights and requests belonging to eligible, staff and superusers."""
        self.assertEqual(
            self.get_visible_emails(self.normal),
            ({self.normal.email}, {self.normal.email, self.pending_normal.email}),
        )

    def test_eligible_user_can_see_eligible_and_staff_users(self):
        """Allow an eligible user to see both privileged and ordinary users."""
        expected = {user.email for user in (self.normal, self.eligible, self.staff, self.superuser)}
        self.assertEqual(
            self.get_visible_emails(self.eligible),
            (expected, expected | {self.pending_eligible.email, self.pending_normal.email}),
        )

    def test_staff_user_can_see_all_users(self):
        """Preserve staff visibility of all users, including eligible users."""
        expected = {user.email for user in (self.normal, self.eligible, self.staff, self.superuser)}
        self.assertEqual(
            self.get_visible_emails(self.staff),
            (expected, expected | {self.pending_eligible.email, self.pending_normal.email}),
        )

    def test_read_only_administration_member_is_not_eligible(self):
        """A read-only administration membership does not grant privileged visibility."""
        UserRights.objects.filter(user=self.eligible, entity=self.administration).update(role=UserRights.RO)
        expected = {self.normal.email, self.eligible.email}
        self.assertEqual(self.get_visible_emails(self.eligible), (expected, expected | {self.pending_normal.email}))

    def test_removed_mapping_makes_users_visible(self):
        """Visibility follows current eligibility when an auto-join mapping is removed."""
        EntityAutoJoinPermission.objects.filter(entity_type=self.entity.entity_type).delete()
        rights = {self.normal.email, self.eligible.email}
        requests = rights | {self.pending_eligible.email, self.pending_normal.email}
        self.assertEqual(self.get_visible_emails(self.normal), (rights, requests))

    def test_auto_join_eligibility_does_not_grant_access_to_the_page(self):
        """Eligibility alone does not bypass the existing entity permissions."""
        self.client.force_login(self.pending_eligible)
        response = self.client.get(reverse("api-entity-users-entity-rights-requests"), {"entity_id": self.entity.pk})
        self.assertEqual(response.status_code, 403)

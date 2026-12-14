from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from core.models import Entity, EntityAutoJoinPermission, ExternalAdminRights


class EntityAutoJoinPermissionTest(TestCase):
    def test_external_admin_right_can_be_configured_for_a_company_type(self):
        """A valid configuration can be validated and saved."""
        permission = EntityAutoJoinPermission(
            external_admin_right=ExternalAdminRights.DREAL, entity_type=Entity.BIOMETHANE_PRODUCER
        )
        permission.full_clean()
        permission.save()

        self.assertTrue(EntityAutoJoinPermission.objects.filter(pk=permission.pk).exists())

    def test_invalid_external_admin_right_is_rejected(self):
        """Only recognized external administration rights can be configured."""
        permission = EntityAutoJoinPermission(external_admin_right="invalid", entity_type=Entity.BIOMETHANE_PRODUCER)

        with self.assertRaises(ValidationError) as error:
            permission.full_clean()

        self.assertIn("external_admin_right", error.exception.message_dict)

    def test_target_excludes_administrations_unknown_and_invalid_values(self):
        """Administrative and unrecognized target types are rejected."""
        for entity_type in (Entity.ADMIN, Entity.EXTERNAL_ADMIN, Entity.UNKNOWN, "invalid"):
            with self.subTest(entity_type=entity_type):
                permission = EntityAutoJoinPermission(
                    external_admin_right=ExternalAdminRights.DREAL, entity_type=entity_type
                )
                with self.assertRaises(ValidationError) as error:
                    permission.full_clean()
                self.assertIn("entity_type", error.exception.message_dict)

    def test_unique_per_right_and_target(self):
        """The database rejects duplicate pairs but allows other rights and targets."""
        EntityAutoJoinPermission.objects.create(
            external_admin_right=ExternalAdminRights.DREAL, entity_type=Entity.BIOMETHANE_PRODUCER
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            EntityAutoJoinPermission.objects.create(
                external_admin_right=ExternalAdminRights.DREAL, entity_type=Entity.BIOMETHANE_PRODUCER
            )

        EntityAutoJoinPermission.objects.create(
            external_admin_right=ExternalAdminRights.DREAL, entity_type=Entity.BIOMETHANE_PROVIDER
        )
        EntityAutoJoinPermission.objects.create(
            external_admin_right=ExternalAdminRights.ADEME, entity_type=Entity.BIOMETHANE_PRODUCER
        )

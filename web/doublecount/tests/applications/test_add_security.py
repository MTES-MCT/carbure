import os
from datetime import date
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework import status

from core.models import Entity, ExternalAdminRights, UserRights
from core.tests_utils import setup_current_user
from doublecount.factories.agreement import DoubleCountingRegistrationFactory
from doublecount.factories.application import DoubleCountingApplicationFactory
from doublecount.factories.doc_file import DoubleCountingDocFileFactory
from doublecount.models import DoubleCountingApplication, DoubleCountingDocFile
from doublecount.views.applications.mixins.add_application import DoubleCountingAddError
from entity.factories.entity import EntityFactory
from transactions.factories.production_site import ProductionSiteFactory
from transactions.models import EntitySite


@patch("doublecount.views.applications.mixins.add_application.send_dca_confirmation_email")
@patch("doublecount.views.applications.mixins.add_application.AddActionMixin.upload_file_to_s3")
@patch("doublecount.views.applications.mixins.add_application.load_dc_filepath")
class AddApplicationSecurityTest(TestCase):
    fixtures = ["json/biofuels.json", "json/feedstock.json", "json/countries.json"]

    def setUp(self):
        self.producer = EntityFactory.create(name="Security producer", entity_type=Entity.PRODUCER)
        self.other_producer = EntityFactory.create(name="Other security producer", entity_type=Entity.PRODUCER)
        self.admin = EntityFactory.create(name="Security admin", entity_type=Entity.ADMIN)
        self.external_admin = EntityFactory.create(name="External security admin", entity_type=Entity.EXTERNAL_ADMIN)
        ExternalAdminRights.objects.create(entity=self.external_admin, right=ExternalAdminRights.DOUBLE_COUNTING)
        self.user = setup_current_user(
            self,
            "add-security@carbure.local",
            "Tester",
            "password",
            [(self.producer, UserRights.RW), (self.admin, UserRights.RW), (self.external_admin, UserRights.RW)],
            is_staff=True,
        )
        self.site = ProductionSiteFactory.create(
            name="Security site",
            created_by=self.producer,
            address="1 rue de la Paix",
            city="Paris",
            postal_code="75000",
            dc_number="123",
        )
        self.other_site = ProductionSiteFactory.create(
            name="Other security site",
            created_by=self.other_producer,
            address="2 rue de la Paix",
            city="Paris",
            postal_code="75000",
            dc_number="456",
        )

    def post_application(self, entity=None, producer=None, site=None, **extra):
        data = {
            "entity_id": (entity or self.producer).pk,
            "producer_id": (producer or self.producer).pk,
            "production_site_id": (site or self.site).pk,
            "file": SimpleUploadedFile("application.xlsx", b"fixture"),
            "extra_files": [SimpleUploadedFile("proof.pdf", b"proof")],
            **extra,
        }
        return self.client.post(reverse("double-counting-applications-add"), data)

    def set_fixture_path(self, load):
        load.return_value = os.path.join(
            os.environ["CARBURE_HOME"], "web/fixtures/csv/test_data/dc_agreement_application_valid.xlsx"
        )

    def test_producer_can_submit_and_replace_own_application(self, load, upload, email):
        self.set_fixture_path(load)
        self.user.is_staff = False
        self.user.save(update_fields=["is_staff"])
        response = self.post_application()
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        original = DoubleCountingApplication.objects.get(producer=self.producer, production_site=self.site)
        response = self.client.post(
            reverse("double-counting-applications-add") + f"?entity_id={self.producer.pk}",
            {
                "entity_id": self.producer.pk,
                "producer_id": self.producer.pk,
                "production_site_id": self.site.pk,
                "file": SimpleUploadedFile("application.xlsx", b"fixture"),
                "extra_files": [SimpleUploadedFile("proof.pdf", b"proof")],
                "should_replace": True,
            },
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(DoubleCountingApplication.objects.filter(pk=original.pk).exists())
        self.assertTrue(DoubleCountingApplication.objects.filter(producer=self.producer, production_site=self.site).exists())

    def test_producer_cannot_replace_accepted_application(self, load, upload, email):
        self.set_fixture_path(load)
        original = DoubleCountingApplicationFactory.create(
            producer=self.producer,
            production_site=self.site,
            period_start=date(2023, 1, 1),
            period_end=date(2024, 12, 31),
            status=DoubleCountingApplication.ACCEPTED,
        )
        response = self.post_application(should_replace=True)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(DoubleCountingApplication.objects.filter(pk=original.pk).exists())

    def test_producer_cannot_target_another_producer_or_site(self, load, upload, email):
        self.set_fixture_path(load)
        other = DoubleCountingApplicationFactory.create(
            producer=self.other_producer,
            production_site=self.other_site,
            period_start=date(2023, 1, 1),
            period_end=date(2024, 12, 31),
            status=DoubleCountingApplication.PENDING,
        )
        EntitySite.objects.create(entity=self.producer, site=self.other_site, ownership_type=EntitySite.THIRD_PARTY)
        for producer, site in [
            (self.other_producer, self.other_site),
            (self.other_producer, self.site),
            (self.producer, self.other_site),
        ]:
            with self.subTest(producer=producer.pk, site=site.pk):
                response = self.post_application(producer=producer, site=site, should_replace=True)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertTrue(DoubleCountingApplication.objects.filter(pk=other.pk).exists())
                self.assertEqual(DoubleCountingApplication.objects.count(), 1)

    def test_replacement_does_not_delete_other_producers_application_on_same_site(self, load, upload, email):
        self.set_fixture_path(load)
        other = DoubleCountingApplicationFactory.create(
            producer=self.other_producer,
            production_site=self.site,
            period_start=date(2023, 1, 1),
            period_end=date(2024, 12, 31),
            status=DoubleCountingApplication.PENDING,
        )
        response = self.post_application(should_replace=True)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(DoubleCountingApplication.objects.filter(pk=other.pk).exists())
        self.assertTrue(DoubleCountingApplication.objects.filter(producer=self.producer, production_site=self.site).exists())

    def test_producer_cannot_link_certificate(self, load, upload, email):
        self.set_fixture_path(load)
        agreement = DoubleCountingRegistrationFactory.create(production_site=self.other_site)
        previous_application = agreement.application_id
        response = self.post_application(certificate_id=agreement.certificate_id)
        agreement.refresh_from_db()
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(agreement.application_id, previous_application)
        application = DoubleCountingApplication.objects.get(producer=self.producer, production_site=self.site)
        self.assertNotEqual(application.certificate_id, agreement.certificate_id)

    def test_existing_agreement_blocks_producer_even_with_certificate_id(self, load, upload, email):
        self.set_fixture_path(load)
        original = DoubleCountingApplicationFactory.create(
            producer=self.producer,
            production_site=self.site,
            period_start=date(2023, 1, 1),
            period_end=date(2024, 12, 31),
            status=DoubleCountingApplication.PENDING,
        )
        agreement = DoubleCountingRegistrationFactory.create(
            production_site=self.site, valid_from=date(2023, 1, 1), valid_until=date(2024, 12, 31)
        )
        previous_application = agreement.application_id
        for certificate_id in ("", agreement.certificate_id, "UNKNOWN"):
            with self.subTest(certificate_id=certificate_id):
                response = self.post_application(should_replace=True, certificate_id=certificate_id)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertEqual(response.json()["message"], DoubleCountingAddError.AGREEMENT_ALREADY_EXISTS)
                self.assertTrue(DoubleCountingApplication.objects.filter(pk=original.pk).exists())
                agreement.refresh_from_db()
                self.assertEqual(agreement.application_id, previous_application)

    def test_admin_can_submit_and_link_certificate(self, load, upload, email):
        self.set_fixture_path(load)
        agreement = DoubleCountingRegistrationFactory.create(production_site=self.other_site)
        response = self.post_application(
            entity=self.admin,
            producer=self.other_producer,
            site=self.other_site,
            certificate_id=agreement.certificate_id,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        agreement.refresh_from_db()
        self.assertEqual(agreement.application.producer, self.other_producer)
        self.assertEqual(agreement.application.production_site, self.other_site)

    def test_external_admin_can_submit(self, load, upload, email):
        self.set_fixture_path(load)
        self.user.is_staff = False
        self.user.save(update_fields=["is_staff"])
        response = self.post_application(entity=self.external_admin, producer=self.other_producer, site=self.other_site)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_admin_cannot_submit_another_producers_site(self, load, upload, email):
        self.set_fixture_path(load)
        original = DoubleCountingApplicationFactory.create(
            producer=self.other_producer,
            production_site=self.other_site,
            period_start=date(2023, 1, 1),
            period_end=date(2024, 12, 31),
            status=DoubleCountingApplication.PENDING,
        )
        response = self.post_application(entity=self.admin, site=self.other_site, should_replace=True)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(DoubleCountingApplication.objects.filter(pk=original.pk).exists())
        self.assertEqual(DoubleCountingApplication.objects.count(), 1)

    def test_only_admin_can_submit_an_orphan_site(self, load, upload, email):
        self.set_fixture_path(load)
        self.site.created_by = None
        self.site.save(update_fields=["created_by"])
        response = self.post_application()
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(DoubleCountingApplication.objects.exists())

        response = self.post_application(entity=self.admin)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(DoubleCountingApplication.objects.filter(producer=self.producer, production_site=self.site).exists())

    def test_admin_can_replace_application_for_selected_site(self, load, upload, email):
        self.set_fixture_path(load)
        original = DoubleCountingApplicationFactory.create(
            producer=self.other_producer,
            production_site=self.other_site,
            period_start=date(2023, 1, 1),
            period_end=date(2024, 12, 31),
            status=DoubleCountingApplication.REJECTED,
        )
        response = self.post_application(
            entity=self.admin, producer=self.other_producer, site=self.other_site, should_replace=True
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(DoubleCountingApplication.objects.filter(pk=original.pk).exists())
        self.assertTrue(
            DoubleCountingApplication.objects.filter(producer=self.other_producer, production_site=self.other_site).exists()
        )

    def test_admin_can_replace_application_and_relink_its_agreement(self, load, upload, email):
        self.set_fixture_path(load)
        original = DoubleCountingApplicationFactory.create(
            producer=self.other_producer,
            production_site=self.other_site,
            period_start=date(2023, 1, 1),
            period_end=date(2024, 12, 31),
            status=DoubleCountingApplication.PENDING,
        )
        agreement = DoubleCountingRegistrationFactory.create(
            production_site=self.other_site,
            valid_from=date(2023, 1, 1),
            valid_until=date(2024, 12, 31),
            application=original,
        )
        response = self.post_application(
            entity=self.admin,
            producer=self.other_producer,
            site=self.other_site,
            should_replace=True,
            certificate_id=agreement.certificate_id,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(DoubleCountingApplication.objects.filter(pk=original.pk).exists())
        agreement.refresh_from_db()
        self.assertEqual(agreement.application.producer, self.other_producer)
        self.assertEqual(agreement.application.production_site, self.other_site)
        self.assertEqual(agreement.application.certificate_id, agreement.certificate_id)

    def test_admin_rejects_duplicate_agreement_without_certificate_id(self, load, upload, email):
        self.set_fixture_path(load)
        DoubleCountingRegistrationFactory.create(
            production_site=self.other_site, valid_from=date(2023, 1, 1), valid_until=date(2024, 12, 31)
        )
        response = self.post_application(entity=self.admin, producer=self.other_producer, site=self.other_site)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.json()["message"], DoubleCountingAddError.AGREEMENT_ALREADY_EXISTS)

    def test_admin_replacement_preserves_data_on_agreement_errors(self, load, upload, email):
        self.set_fixture_path(load)
        original = DoubleCountingApplicationFactory.create(
            producer=self.other_producer,
            production_site=self.other_site,
            period_start=date(2023, 1, 1),
            period_end=date(2024, 12, 31),
            status=DoubleCountingApplication.PENDING,
        )
        document = DoubleCountingDocFileFactory.create(dca=original, link_expiry_dt=timezone.now())
        agreement = DoubleCountingRegistrationFactory.create(
            production_site=self.other_site,
            valid_from=date(2023, 1, 1),
            valid_until=date(2024, 12, 31),
            application=original,
        )
        for certificate_id, error in [
            ("UNKNOWN", DoubleCountingAddError.AGREEMENT_NOT_FOUND),
            ("", DoubleCountingAddError.AGREEMENT_ALREADY_EXISTS),
        ]:
            with self.subTest(certificate_id=certificate_id):
                response = self.post_application(
                    entity=self.admin,
                    producer=self.other_producer,
                    site=self.other_site,
                    should_replace=True,
                    certificate_id=certificate_id,
                )
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertEqual(response.json()["message"], error)
                self.assertTrue(DoubleCountingApplication.objects.filter(pk=original.pk).exists())
                self.assertTrue(DoubleCountingDocFile.objects.filter(pk=document.pk, dca=original).exists())
                agreement.refresh_from_db()
                self.assertEqual(agreement.application_id, original.pk)

    def test_read_only_and_non_staff_admin_cannot_submit(self, load, upload, email):
        for entity in (self.producer, self.admin, self.external_admin):
            with self.subTest(entity=entity.pk):
                UserRights.objects.filter(user=self.user, entity=entity).update(role=UserRights.RO)
                self.assertEqual(self.post_application(entity=entity).status_code, status.HTTP_403_FORBIDDEN)
                UserRights.objects.filter(user=self.user, entity=entity).update(role=UserRights.RW)
        self.user.is_staff = False
        self.user.save(update_fields=["is_staff"])
        self.assertEqual(self.post_application(entity=self.admin).status_code, status.HTTP_403_FORBIDDEN)
        ExternalAdminRights.objects.filter(entity=self.external_admin).delete()
        self.assertEqual(self.post_application(entity=self.external_admin).status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.post_application(entity=self.other_producer).status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(DoubleCountingApplication.objects.exists())

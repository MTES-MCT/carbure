from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse

from core.models import Entity, ExternalAdminRights, UserRights
from core.tests_utils import setup_current_user
from elec.factories import ElecProvisionCertificateQualichargeFactory
from elec.models import ElecProvisionCertificate, ElecProvisionCertificateQualicharge
from entity.factories import EntityFactory


class BulkUpdateMixinTest(TestCase):
    """Integration tests for the bulk update mixin - focuses on validation state transitions"""

    def setUp(self):
        # Create admin entity with ELEC rights for DGEC validation tests
        self.admin_entity = EntityFactory.create(
            name="Admin DGEC",
            entity_type=Entity.EXTERNAL_ADMIN,
        )
        ExternalAdminRights.objects.create(entity=self.admin_entity, right=ExternalAdminRights.ELEC)

        self.cpo = EntityFactory.create(
            name="Test CPO",
            entity_type=Entity.CPO,
            has_elec=True,
            registration_id="123456789",
        )

        self.cert1 = ElecProvisionCertificateQualichargeFactory.create(
            cpo=self.cpo,
            operating_unit="FR001",
            station_id="FRXYZP111111",
            energy_amount=1000.0,
            validated_by=ElecProvisionCertificateQualicharge.NO_ONE,
        )

        self.cert2 = ElecProvisionCertificateQualichargeFactory.create(
            cpo=self.cpo,
            operating_unit="FR001",
            station_id="FRXYZP222222",
            energy_amount=2000.0,
            validated_by=ElecProvisionCertificateQualicharge.NO_ONE,
        )

        self.user_cpo = setup_current_user(
            self,
            "tester@carbure.local",
            "Tester",
            "gogogo",
            [(self.cpo, "RW")],
        )

        self.user = self.user_cpo  # Default user

        # Base data for tests
        self.data = {
            "certificate_ids": [self.cert1.id, self.cert2.id],
            "validated_by": ElecProvisionCertificateQualicharge.CPO,
        }

        self.post_params = {
            "path": reverse("elec-provision-certificate-qualicharge-bulk-update"),
            "query_params": {"entity_id": self.cpo.id},
            "content_type": "application/json",
        }

    def test_bulk_update_no_one_to_cpo(self):
        """Test updating from NO_ONE to CPO"""
        response = self.client.post(
            **self.post_params,
            data=self.data,
        )

        self.assertEqual(response.status_code, 200)

        self.cert1.refresh_from_db()
        self.cert2.refresh_from_db()
        self.assertEqual(self.cert1.validated_by, ElecProvisionCertificateQualicharge.CPO)
        self.assertEqual(self.cert2.validated_by, ElecProvisionCertificateQualicharge.CPO)

        # No provision certificate should be created
        self.assertEqual(ElecProvisionCertificate.objects.count(), 0)

    def test_read_only_cpo_cannot_validate_but_can_list(self):
        """A write role on another entity must not permit validation for a read-only CPO."""
        UserRights.objects.filter(user=self.user_cpo, entity=self.cpo).update(role=UserRights.RO)
        other_cpo = EntityFactory.create(entity_type=Entity.CPO, has_elec=True)
        UserRights.objects.create(user=self.user_cpo, entity=other_cpo, role=UserRights.RW)
        self.cert2.validated_by = ElecProvisionCertificateQualicharge.DGEC
        self.cert2.save(update_fields=["validated_by"])

        response = self.client.post(**self.post_params, data=self.data)

        self.assertEqual(response.status_code, 403)
        self.cert1.refresh_from_db()
        self.cert2.refresh_from_db()
        self.assertEqual(self.cert1.validated_by, ElecProvisionCertificateQualicharge.NO_ONE)
        self.assertEqual(self.cert2.validated_by, ElecProvisionCertificateQualicharge.DGEC)
        self.assertFalse(ElecProvisionCertificate.objects.exists())

        response = self.client.get(
            reverse("elec-provision-certificate-qualicharge-list"), query_params={"entity_id": self.cpo.id}
        )
        self.assertEqual(response.status_code, 200)

    def test_cpo_admin_can_validate(self):
        """Test that a CPO admin can validate a certificate."""
        UserRights.objects.filter(user=self.user_cpo, entity=self.cpo).update(role=UserRights.ADMIN)

        response = self.client.post(**self.post_params, data=self.data)

        self.assertEqual(response.status_code, 200)
        self.cert1.refresh_from_db()
        self.assertEqual(self.cert1.validated_by, ElecProvisionCertificateQualicharge.CPO)

    def test_bulk_update_no_one_to_dgec(self):
        """Test updating from NO_ONE to DGEC"""
        # Switch to admin user for DGEC validation
        self.user = setup_current_user(
            self,
            "admin@carbure.local",
            "Admin",
            "adminpwd",
            [(self.admin_entity, "ADMIN")],
        )

        self.data["validated_by"] = ElecProvisionCertificateQualicharge.DGEC
        self.post_params["query_params"]["entity_id"] = self.admin_entity.id

        response = self.client.post(
            **self.post_params,
            data=self.data,
        )

        self.assertEqual(response.status_code, 200)

        self.cert1.refresh_from_db()
        self.cert2.refresh_from_db()
        self.assertEqual(self.cert1.validated_by, ElecProvisionCertificateQualicharge.DGEC)
        self.assertEqual(self.cert2.validated_by, ElecProvisionCertificateQualicharge.DGEC)

    def test_bulk_update_rejects_direct_double_validation(self):
        """Neither a CPO nor an admin can directly request double validation."""
        self.cert2.validated_by = ElecProvisionCertificateQualicharge.DGEC
        self.cert2.save(update_fields=["validated_by"])
        self.data["validated_by"] = ElecProvisionCertificateQualicharge.BOTH

        for entity in (self.cpo, self.admin_entity):
            with self.subTest(entity=entity.entity_type):
                if entity == self.admin_entity:
                    setup_current_user(self, "admin@carbure.local", "Admin", "adminpwd", [(entity, "ADMIN")])
                self.post_params["query_params"]["entity_id"] = entity.id
                response = self.client.post(**self.post_params, data=self.data)

                self.assertEqual(response.status_code, 400)
                self.assertIn("validated_by", response.json())
                self.cert1.refresh_from_db()
                self.cert2.refresh_from_db()
                self.assertEqual(self.cert1.validated_by, ElecProvisionCertificateQualicharge.NO_ONE)
                self.assertEqual(self.cert2.validated_by, ElecProvisionCertificateQualicharge.DGEC)
                self.assertFalse(ElecProvisionCertificate.objects.exists())

    def test_bulk_update_cpo_to_both(self):
        """Test updating from CPO to BOTH (DGEC validation)"""
        # Switch to admin user for DGEC validation
        self.user = setup_current_user(
            self,
            "admin@carbure.local",
            "Admin",
            "adminpwd",
            [(self.admin_entity, "ADMIN")],
        )

        self.cert1.validated_by = ElecProvisionCertificateQualicharge.CPO
        self.cert1.save()
        self.cert2.validated_by = ElecProvisionCertificateQualicharge.CPO
        self.cert2.save()

        self.data["validated_by"] = ElecProvisionCertificateQualicharge.DGEC
        self.post_params["query_params"]["entity_id"] = self.admin_entity.id

        response = self.client.post(
            **self.post_params,
            data=self.data,
        )

        self.assertEqual(response.status_code, 200)

        self.cert1.refresh_from_db()
        self.cert2.refresh_from_db()
        self.assertEqual(self.cert1.validated_by, ElecProvisionCertificateQualicharge.BOTH)
        self.assertEqual(self.cert2.validated_by, ElecProvisionCertificateQualicharge.BOTH)

        # An aggregated provision certificate should be created
        self.assertEqual(ElecProvisionCertificate.objects.count(), 1)

    def test_bulk_update_dgec_to_both(self):
        """Test updating from DGEC to BOTH (CPO validation)"""
        self.cert1.validated_by = ElecProvisionCertificateQualicharge.DGEC
        self.cert1.save()
        self.cert2.validated_by = ElecProvisionCertificateQualicharge.DGEC
        self.cert2.save()

        response = self.client.post(
            **self.post_params,
            data=self.data,
        )

        self.assertEqual(response.status_code, 200)

        self.cert1.refresh_from_db()
        self.cert2.refresh_from_db()
        self.assertEqual(self.cert1.validated_by, ElecProvisionCertificateQualicharge.BOTH)
        self.assertEqual(self.cert2.validated_by, ElecProvisionCertificateQualicharge.BOTH)

        # An aggregated provision certificate should be created
        self.assertEqual(ElecProvisionCertificate.objects.count(), 1)

    def test_different_ratios_create_separate_certificates(self):
        """Double validation creates one certificate per renewable ratio."""
        self.cert1.validated_by = ElecProvisionCertificateQualicharge.DGEC
        self.cert1.enr_ratio = 0.25
        self.cert1.save()
        self.cert2.validated_by = ElecProvisionCertificateQualicharge.DGEC
        self.cert2.enr_ratio = 0.3
        self.cert2.save()
        response = self.client.post(**self.post_params, data=self.data)

        self.assertEqual(response.status_code, 200)
        self.cert1.refresh_from_db()
        self.cert2.refresh_from_db()
        self.assertEqual(self.cert1.validated_by, ElecProvisionCertificateQualicharge.BOTH)
        self.assertEqual(self.cert2.validated_by, ElecProvisionCertificateQualicharge.BOTH)
        self.assertEqual(
            list(ElecProvisionCertificate.objects.order_by("enr_ratio").values_list("enr_ratio", "energy_amount")),
            [(0.25, 250.0), (0.3, 600.0)],
        )

    def test_bulk_update_already_both_error(self):
        """Test that a certificate already BOTH cannot be updated"""
        self.cert1.validated_by = ElecProvisionCertificateQualicharge.BOTH
        self.cert1.save()

        response = self.client.post(
            **self.post_params,
            data=self.data,
        )

        self.assertEqual(response.status_code, 200)
        json_response = response.json()
        self.assertIn("errors", json_response)
        self.assertTrue(len(json_response["errors"]) > 0)

        # Only cert2 should be updated
        self.cert1.refresh_from_db()
        self.cert2.refresh_from_db()
        self.assertEqual(self.cert1.validated_by, ElecProvisionCertificateQualicharge.BOTH)  # Unchanged
        self.assertEqual(self.cert2.validated_by, ElecProvisionCertificateQualicharge.CPO)  # Updated

    def test_bulk_update_no_certificates_found(self):
        """Test with non-existent certificate IDs"""
        self.data["certificate_ids"] = [99999]

        response = self.client.post(
            **self.post_params,
            data=self.data,
        )

        self.assertEqual(response.status_code, 400)
        json_response = response.json()
        self.assertIn("No valid certificates found", json_response["errors"][0])

    def test_bulk_update_mixed_validation_states(self):
        """Test updating with mixed validation states"""
        # Switch to admin user for DGEC validation
        self.user = setup_current_user(
            self,
            "admin@carbure.local",
            "Admin",
            "adminpwd",
            [(self.admin_entity, "ADMIN")],
        )

        self.cert1.validated_by = ElecProvisionCertificateQualicharge.NO_ONE
        self.cert1.save()
        self.cert2.validated_by = ElecProvisionCertificateQualicharge.CPO
        self.cert2.save()

        self.data["validated_by"] = ElecProvisionCertificateQualicharge.DGEC
        self.post_params["query_params"]["entity_id"] = self.admin_entity.id

        response = self.client.post(
            **self.post_params,
            data=self.data,
        )

        self.assertEqual(response.status_code, 200)

        self.cert1.refresh_from_db()
        self.cert2.refresh_from_db()
        # cert1 (NO_ONE) -> DGEC
        self.assertEqual(self.cert1.validated_by, ElecProvisionCertificateQualicharge.DGEC)
        # cert2 (CPO) + DGEC -> BOTH
        self.assertEqual(self.cert2.validated_by, ElecProvisionCertificateQualicharge.BOTH)

    def test_bulk_update_status_filter_creates_certificate_after_transition(self):
        """Test that updating by status filter creates a provision certificate after transitioning to BOTH."""
        self.cert1.validated_by = ElecProvisionCertificateQualicharge.DGEC
        self.cert1.save(update_fields=["validated_by"])
        self.data = {
            "status": [ElecProvisionCertificateQualicharge.DGEC],
            "validated_by": ElecProvisionCertificateQualicharge.CPO,
        }

        response = self.client.post(**self.post_params, data=self.data)

        self.assertEqual(response.status_code, 200)
        self.cert1.refresh_from_db()
        self.cert2.refresh_from_db()
        self.assertEqual(self.cert1.validated_by, ElecProvisionCertificateQualicharge.BOTH)
        self.assertEqual(self.cert2.validated_by, ElecProvisionCertificateQualicharge.NO_ONE)
        certificate = ElecProvisionCertificate.objects.get()
        self.assertEqual(certificate.energy_amount, 250.0)

    def test_bulk_update_only_creates_certificates_for_newly_double_validated(self):
        """Test that only newly double validated certificates create provision certificates."""
        self.cert1.validated_by = ElecProvisionCertificateQualicharge.BOTH
        self.cert1.save(update_fields=["validated_by"])
        self.cert2.validated_by = ElecProvisionCertificateQualicharge.DGEC
        self.cert2.save(update_fields=["validated_by"])

        response = self.client.post(**self.post_params, data=self.data)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["errors"][0]["certificate_id"], self.cert1.id)
        certificate = ElecProvisionCertificate.objects.get()
        self.assertEqual(certificate.energy_amount, 500.0)

    @patch(
        "elec.views.provision_certificate_qualicharge.mixins.bulk_update.create_provision_certificates_from_qualicharge",
        side_effect=RuntimeError("Certificate creation failed"),
    )
    def test_bulk_update_rolls_back_statuses_if_certificate_creation_fails(self, _create_certificates):
        """Test that if certificate creation fails, the status updates are rolled back."""
        self.cert1.validated_by = ElecProvisionCertificateQualicharge.DGEC
        self.cert1.save(update_fields=["validated_by"])

        with self.assertLogs("django.request", level="ERROR"):
            with self.assertRaises(RuntimeError):
                self.client.post(**self.post_params, data=self.data)

        self.cert1.refresh_from_db()
        self.cert2.refresh_from_db()
        self.assertEqual(self.cert1.validated_by, ElecProvisionCertificateQualicharge.DGEC)
        self.assertEqual(self.cert2.validated_by, ElecProvisionCertificateQualicharge.NO_ONE)
        self.assertFalse(ElecProvisionCertificate.objects.exists())

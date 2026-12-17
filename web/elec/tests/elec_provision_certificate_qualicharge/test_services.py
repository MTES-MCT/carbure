import datetime
from unittest.mock import patch

from django.test import TestCase

from core.models import Entity
from elec.factories.provision_certificate_qualicharge import ElecProvisionCertificateQualichargeFactory
from elec.models import ElecProvisionCertificate, ElecProvisionCertificateQualicharge
from elec.services.qualicharge import (
    CERTIFICATE_PROCESSING_ERROR,
    CERTIFICATE_PROCESSING_ERROR_MESSAGE,
    _prepare_certificates_bulk,
    create_provision_certificates_from_qualicharge,
    process_certificates_batch,
    resolve_cpo,
)
from transactions.models import YearConfig


class ResolveCpoTest(TestCase):
    """Tests for the resolve_cpo function"""

    @classmethod
    def setUpTestData(cls):
        """Create test entities (not modified during tests)"""
        cls.cpo_single = Entity.objects.create(
            name="Test CPO",
            entity_type=Entity.CPO,
            registration_id="111111111",
        )

        # Multiple entities with same SIREN - with master
        Entity.objects.create(
            name="CPO 1",
            entity_type=Entity.CPO,
            registration_id="222222222",
            is_master=False,
        )
        cls.master_cpo = Entity.objects.create(
            name="CPO Master",
            entity_type=Entity.CPO,
            registration_id="222222222",
            is_master=True,
        )

        # Multiple entities with same SIREN - without master
        Entity.objects.create(
            name="CPO A",
            entity_type=Entity.CPO,
            registration_id="333333333",
            is_master=False,
        )
        Entity.objects.create(
            name="CPO B",
            entity_type=Entity.CPO,
            registration_id="333333333",
            is_master=False,
        )

    def test_resolve_existing_entity(self):
        """Test resolving an existing entity"""
        result_cpo, unknown_siren = resolve_cpo("111111111")
        self.assertEqual(result_cpo, self.cpo_single)
        self.assertIsNone(unknown_siren)

    def test_resolve_non_existing_entity(self):
        """Test resolving a non-existing entity"""
        result_cpo, unknown_siren = resolve_cpo("999999999")
        self.assertIsNone(result_cpo)
        self.assertEqual(unknown_siren, "999999999")

    def test_resolve_multiple_entities_with_master(self):
        """Test resolving with multiple entities, including a master"""
        result_cpo, unknown_siren = resolve_cpo("222222222")
        self.assertEqual(result_cpo, self.master_cpo)
        self.assertIsNone(unknown_siren)

    def test_resolve_multiple_entities_without_master(self):
        """Test resolving with multiple entities without a master"""
        result_cpo, unknown_siren = resolve_cpo("333333333")
        self.assertIsNone(result_cpo)
        self.assertEqual(unknown_siren, "333333333")


class ProcessCertificatesBatchTest(TestCase):
    """Tests for the process_certificates_batch function - orchestration only"""

    def setUp(self):
        # Create YearConfig for tests
        YearConfig.objects.get_or_create(year=2023, defaults={"renewable_share": 0.25})

        self.cpo = Entity.objects.create(
            name="Test CPO",
            entity_type=Entity.CPO,
            registration_id="123456789",
        )

        self.validated_data = [
            {
                "siren": "123456789",
                "operational_units": [
                    {
                        "code": "FR001",
                        "from": datetime.date(2023, 1, 1),
                        "to": datetime.date(2023, 3, 31),
                        "stations": [
                            {
                                "id": "FRXYZP123456",
                                "energy": 1000.0,
                                "is_controlled": True,
                            }
                        ],
                    }
                ],
            }
        ]

    def test_process_valid_batch(self):
        """Test orchestration with valid data"""
        errors, stats = process_certificates_batch(self.validated_data)

        self.assertEqual(len(errors), 0)
        self.assertEqual(ElecProvisionCertificateQualicharge.objects.count(), 1)

    def test_process_multiple_items(self):
        """Test orchestration with multiple items in batch"""
        self.validated_data.append(
            {
                "siren": "999999999",
                "operational_units": [
                    {
                        "code": "FR002",
                        "from": datetime.date(2023, 1, 1),
                        "to": datetime.date(2023, 3, 31),
                        "stations": [
                            {
                                "id": "FRXYZP999999",
                                "energy": 500.0,
                                "is_controlled": False,
                            }
                        ],
                    }
                ],
            }
        )

        errors, stats = process_certificates_batch(self.validated_data)

        self.assertEqual(len(errors), 0)
        # Should create certificates for both items
        self.assertEqual(ElecProvisionCertificateQualicharge.objects.count(), 2)

    def test_batch_rejects_key_if_any_matching_certificate_is_double_validated(self):
        """Test that the batch rejects any key if a matching certificate is already double-validated."""
        validated = ElecProvisionCertificateQualichargeFactory(
            cpo=self.cpo, station_id="FRXYZP123456", double_validated=True, energy_amount=500.0
        )
        duplicate = ElecProvisionCertificateQualichargeFactory(
            cpo=self.cpo, station_id=validated.station_id, energy_amount=700.0
        )

        errors, _ = process_certificates_batch(self.validated_data)

        self.assertEqual(len(errors), 1)
        self.assertIn("already validated", errors[0]["error"])
        validated.refresh_from_db()
        duplicate.refresh_from_db()
        self.assertEqual(validated.energy_amount, 500.0)
        self.assertEqual(duplicate.energy_amount, 700.0)


class PrepareCertificatesBulkTest(TestCase):
    """Tests for the _prepare_certificates_bulk function"""

    def setUp(self):
        # Create YearConfig for tests
        YearConfig.objects.get_or_create(year=2023, defaults={"renewable_share": 0.25})

        self.cpo = Entity.objects.create(
            name="Test CPO",
            entity_type=Entity.CPO,
            registration_id="123456789",
        )

        self.unit_data = {
            "code": "FR001",
            "from": datetime.date(2023, 1, 1),
            "to": datetime.date(2023, 3, 31),
            "stations": [
                {
                    "id": "FRXYZP123456",
                    "energy": 1000.0,
                    "is_controlled": True,
                }
            ],
        }
        self.double_validated = set()
        self.existing_certs = {}
        self.to_create = []
        self.to_update = []

    def test_create_certificate_with_cpo(self):
        """Test creating certificate with a valid CPO"""
        errors = _prepare_certificates_bulk(
            self.unit_data, self.cpo, None, self.double_validated, self.existing_certs, self.to_create, self.to_update
        )

        self.assertEqual(len(errors), 0)
        self.assertEqual(len(self.to_create), 1)
        self.assertEqual(len(self.to_update), 0)
        cert = self.to_create[0]
        self.assertEqual(cert.cpo, self.cpo)
        self.assertEqual(cert.station_id, "FRXYZP123456")
        self.assertEqual(cert.energy_amount, 1000.0)
        self.assertEqual(cert.operating_unit, "FR001")

    def test_create_certificate_with_unknown_siren(self):
        """Test creating certificate with unknown SIREN"""
        errors = _prepare_certificates_bulk(
            self.unit_data, None, "999999999", self.double_validated, self.existing_certs, self.to_create, self.to_update
        )

        self.assertEqual(len(errors), 0)
        self.assertEqual(len(self.to_create), 1)
        cert = self.to_create[0]
        self.assertIsNone(cert.cpo)
        self.assertEqual(cert.unknown_siren, "999999999")

    def test_reject_double_validated_certificate(self):
        """Test rejecting already double-validated certificates"""
        self.double_validated = {("FRXYZP123456", datetime.date(2023, 1, 1), datetime.date(2023, 3, 31))}

        errors = _prepare_certificates_bulk(
            self.unit_data, self.cpo, None, self.double_validated, self.existing_certs, self.to_create, self.to_update
        )

        self.assertEqual(len(errors), 1)
        self.assertIn("already validated", errors[0]["error"])
        self.assertEqual(len(self.to_create), 0)
        self.assertEqual(len(self.to_update), 0)

    def test_process_multiple_stations(self):
        """Test processing multiple stations in one operational unit"""
        self.unit_data["stations"].append(
            {
                "id": "FRXYZP222222",
                "energy": 2000.0,
                "is_controlled": False,
            }
        )

        errors = _prepare_certificates_bulk(
            self.unit_data, self.cpo, None, self.double_validated, self.existing_certs, self.to_create, self.to_update
        )

        self.assertEqual(len(errors), 0)
        self.assertEqual(len(self.to_create), 2)

    def test_update_existing_certificate(self):
        """Test updating an existing certificate"""
        existing_cert = ElecProvisionCertificateQualicharge.objects.create(
            cpo=self.cpo,
            station_id="FRXYZP123456",
            date_from=datetime.date(2023, 1, 1),
            date_to=datetime.date(2023, 3, 31),
            year=2023,
            operating_unit="FR001",
            energy_amount=500.0,
            is_controlled_by_qualicharge=False,
        )

        # Add to existing_certs dict
        key = ("FRXYZP123456", datetime.date(2023, 1, 1), datetime.date(2023, 3, 31))
        self.existing_certs[key] = existing_cert

        errors = _prepare_certificates_bulk(
            self.unit_data, self.cpo, None, self.double_validated, self.existing_certs, self.to_create, self.to_update
        )

        self.assertEqual(len(errors), 0)
        self.assertEqual(len(self.to_create), 0)
        self.assertEqual(len(self.to_update), 1)
        cert = self.to_update[0]
        self.assertEqual(cert.energy_amount, 1000.0)  # Updated
        self.assertTrue(cert.is_controlled_by_qualicharge)  # Updated

    @patch("elec.services.qualicharge.ElecProvisionCertificateQualicharge")
    def test_prepare_does_not_expose_internal_exception(self, mock_cert):
        mock_cert.side_effect = RuntimeError()

        errors = _prepare_certificates_bulk(
            self.unit_data,
            self.cpo,
            None,
            self.double_validated,
            self.existing_certs,
            self.to_create,
            self.to_update,
        )

        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0]["station_id"], "FRXYZP123456")
        self.assertEqual(errors[0]["error"], CERTIFICATE_PROCESSING_ERROR)
        self.assertEqual(errors[0]["message"], CERTIFICATE_PROCESSING_ERROR_MESSAGE)
        self.assertEqual(len(self.to_create), 0)
        self.assertEqual(len(self.to_update), 0)


class CreateProvisionCertificatesFromQualichargeTest(TestCase):
    """Tests for the create_provision_certificates_from_qualicharge function"""

    def setUp(self):
        self.cpo = Entity.objects.create(
            name="Test CPO",
            entity_type=Entity.CPO,
            registration_id="123456789",
        )

    def test_create_provision_certificates_with_aggregation(self):
        """Test that certificates are grouped and renewable energy amounts are summed"""
        # Create two double-validated certificates with same CPO, unit, and period
        ElecProvisionCertificateQualichargeFactory(
            double_validated=True,
            cpo=self.cpo,
            operating_unit="FR001",
            date_from=datetime.date(2023, 1, 1),
            date_to=datetime.date(2023, 3, 31),
            year=2023,
            energy_amount=1000.0,
            enr_ratio=0.25,
        )
        ElecProvisionCertificateQualichargeFactory(
            double_validated=True,
            cpo=self.cpo,
            operating_unit="FR001",
            date_from=datetime.date(2023, 1, 1),
            date_to=datetime.date(2023, 3, 31),
            year=2023,
            energy_amount=2000.0,
            enr_ratio=0.25,
        )

        queryset = ElecProvisionCertificateQualicharge.objects.all()
        create_provision_certificates_from_qualicharge(queryset)

        # Should create one aggregated provision certificate
        self.assertEqual(ElecProvisionCertificate.objects.count(), 1)
        cert = ElecProvisionCertificate.objects.first()
        self.assertEqual(cert.cpo, self.cpo)
        self.assertEqual(cert.operating_unit, "FR001")
        # energy_amount = sum(energy_amount * enr_ratio) = (1000 + 2000) * 0.25 = 750
        self.assertEqual(cert.energy_amount, 750.0)
        self.assertEqual(cert.quarter, 1)
        self.assertEqual(cert.year, 2023)
        self.assertEqual(cert.source, ElecProvisionCertificate.QUALICHARGE)
        self.assertEqual(cert.enr_ratio, 0.25)
        # Verify date_from and date_to are stored on the provision certificate
        self.assertEqual(cert.date_from, datetime.date(2023, 1, 1))
        self.assertEqual(cert.date_to, datetime.date(2023, 3, 31))

    def test_different_ratios_create_separate_certificates(self):
        """Sources with the same period and unit are grouped by their renewable ratio."""
        for energy, ratio in [(100.0, 0.25), (300.0, 0.25), (200.0, 0.3)]:
            ElecProvisionCertificateQualichargeFactory(
                double_validated=True, cpo=self.cpo, operating_unit="FR001", energy_amount=energy, enr_ratio=ratio
            )

        create_provision_certificates_from_qualicharge(ElecProvisionCertificateQualicharge.objects.all())

        certificates = ElecProvisionCertificate.objects.order_by("enr_ratio")
        self.assertEqual(
            list(certificates.values_list("enr_ratio", "energy_amount")),
            [(0.25, 100.0), (0.3, 60.0)],
        )
        self.assertTrue(all(cert.source == ElecProvisionCertificate.QUALICHARGE for cert in certificates))

    def test_zero_ratio(self):
        """A zero renewable ratio produces a certificate with zero renewable energy."""
        ElecProvisionCertificateQualichargeFactory(double_validated=True, cpo=self.cpo, enr_ratio=0.0)

        create_provision_certificates_from_qualicharge(ElecProvisionCertificateQualicharge.objects.all())

        cert = ElecProvisionCertificate.objects.get()
        self.assertEqual(cert.enr_ratio, 0.0)
        self.assertEqual(cert.energy_amount, 0.0)

    def test_create_multiple_groups(self):
        """Test that different groups create separate provision certificates"""
        ElecProvisionCertificateQualichargeFactory(
            double_validated=True,
            cpo=self.cpo,
            operating_unit="FR001",
            date_from=datetime.date(2023, 1, 1),
            date_to=datetime.date(2023, 3, 31),
            year=2023,
            energy_amount=1000.0,
            enr_ratio=0.25,
        )
        ElecProvisionCertificateQualichargeFactory(
            double_validated=True,
            cpo=self.cpo,
            operating_unit="FR002",  # Different unit
            date_from=datetime.date(2023, 1, 1),
            date_to=datetime.date(2023, 3, 31),
            year=2023,
            energy_amount=2000.0,
            enr_ratio=0.3,
        )

        queryset = ElecProvisionCertificateQualicharge.objects.all()
        create_provision_certificates_from_qualicharge(queryset)

        # Should create two separate provision certificates
        self.assertEqual(ElecProvisionCertificate.objects.count(), 2)
        self.assertEqual(
            list(ElecProvisionCertificate.objects.order_by("operating_unit").values_list("enr_ratio", flat=True)),
            [0.25, 0.3],
        )

    def test_filter_only_both_validated(self):
        """Test that only BOTH validated certificates are processed"""
        ElecProvisionCertificateQualichargeFactory(
            cpo_validated=True,
            cpo=self.cpo,
            operating_unit="FR001",
            date_from=datetime.date(2023, 1, 1),
            date_to=datetime.date(2023, 3, 31),
            year=2023,
            energy_amount=1000.0,
            enr_ratio=0.25,
        )
        ElecProvisionCertificateQualichargeFactory(
            double_validated=True,
            cpo=self.cpo,
            operating_unit="FR001",
            date_from=datetime.date(2023, 1, 1),
            date_to=datetime.date(2023, 3, 31),
            year=2023,
            energy_amount=2000.0,
            enr_ratio=0.25,
        )

        queryset = ElecProvisionCertificateQualicharge.objects.all()
        create_provision_certificates_from_qualicharge(queryset)

        # Should create only one certificate with energy from the BOTH validated one
        self.assertEqual(ElecProvisionCertificate.objects.count(), 1)
        cert = ElecProvisionCertificate.objects.first()
        # energy_amount = sum(energy_amount * enr_ratio) = 2000 * 0.25 = 500
        self.assertEqual(cert.energy_amount, 500.0)
        self.assertEqual(cert.date_from, datetime.date(2023, 1, 1))
        self.assertEqual(cert.date_to, datetime.date(2023, 3, 31))

    def test_calculate_quarter_from_date(self):
        """Test that quarter is correctly calculated from date_from"""
        test_cases = [
            (datetime.date(2023, 1, 15), 1),
            (datetime.date(2023, 4, 15), 2),
            (datetime.date(2023, 7, 15), 3),
            (datetime.date(2023, 10, 15), 4),
        ]

        for date_from, expected_quarter in test_cases:
            with self.subTest(date=date_from):
                ElecProvisionCertificateQualicharge.objects.all().delete()
                ElecProvisionCertificate.objects.all().delete()

                ElecProvisionCertificateQualichargeFactory(
                    double_validated=True,
                    cpo=self.cpo,
                    operating_unit="FR001",
                    date_from=date_from,
                    date_to=date_from,
                    year=2023,
                    energy_amount=1000.0,
                    enr_ratio=0.25,
                )

                queryset = ElecProvisionCertificateQualicharge.objects.all()
                create_provision_certificates_from_qualicharge(queryset)

                cert = ElecProvisionCertificate.objects.first()
                self.assertEqual(cert.quarter, expected_quarter)

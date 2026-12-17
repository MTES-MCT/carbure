# test with : python web/manage.py test elec.api.admin.audit.meter_readings.tests_audit_meter_readings.ElecAdminAuditMeterReadingsTest.test_accept_application --keepdb  # noqa: E501

import datetime
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse

from core.models import Entity
from core.tests_utils import setup_current_user
from elec.models.elec_audit_sample import ElecAuditSample
from elec.models.elec_charge_point import ElecChargePoint
from elec.models.elec_charge_point_application import ElecChargePointApplication
from elec.models.elec_meter import ElecMeter
from elec.models.elec_meter_reading import ElecMeterReading
from elec.models.elec_meter_reading_application import ElecMeterReadingApplication
from elec.models.elec_provision_certificate import ElecProvisionCertificate


class ElecAdminAuditMeterReadingsTest(TestCase):
    def setUp(self):
        self.admin = Entity.objects.create(
            name="Admin",
            entity_type=Entity.ADMIN,
            has_elec=True,
        )

        self.cpo = Entity.objects.create(
            name="CPO",
            entity_type=Entity.CPO,
            has_elec=True,
        )

        self.user = setup_current_user(
            self,
            "tester@carbure.local",
            "Tester",
            "gogogo",
            [(self.cpo, "RW"), (self.admin, "ADMIN")],
        )

        meter_data = {
            "mid_certificate": "123-456",
            "initial_index": 1000.123,
            "initial_index_date": datetime.date(2023, 6, 29),
            "charge_point": None,
        }

        self.meter = ElecMeter.objects.create(**meter_data)
        self.meter2 = ElecMeter.objects.create(**meter_data)

    def create_application(self):
        charge_point_application = ElecChargePointApplication.objects.create(cpo=self.cpo)

        charge_point1 = ElecChargePoint.objects.create(
            application=charge_point_application,
            cpo=self.cpo,
            charge_point_id="ABCDE12345",
            current_type="AC",
            installation_date=datetime.date(2023, 2, 15),
            current_meter=self.meter,
            measure_reference_point_id="123456",
            station_name="Station",
            station_id="FGHIJ",
            nominal_power=150,
            cpo_name="",
            cpo_siren="",
            latitude=48.8566,
            longitude=2.3522,
        )

        self.meter.charge_point = charge_point1
        self.meter.save()

        charge_point2 = ElecChargePoint.objects.create(
            application=charge_point_application,
            cpo=self.cpo,
            charge_point_id="FGX10398",
            current_type="AC",
            installation_date=datetime.date(2023, 2, 12),
            current_meter=self.meter2,
            measure_reference_point_id="123456",
            station_name="Station",
            station_id="FGHIJ",
            nominal_power=150,
            cpo_name="",
            cpo_siren="",
            latitude=48.9566,
            longitude=2.1522,
        )

        self.meter2.charge_point = charge_point2
        self.meter2.save()

        meter_readings_application = ElecMeterReadingApplication.objects.create(cpo=self.cpo, quarter=3, year=2023)

        meter_reading1 = ElecMeterReading.objects.create(
            extracted_energy=1234,
            reading_date=datetime.date(2023, 8, 29),
            meter=self.meter,
            application=meter_readings_application,
            cpo=self.cpo,
            enr_ratio=0.25,
            operating_unit="FR001",
        )

        meter_reading2 = ElecMeterReading.objects.create(
            extracted_energy=8900,
            reading_date=datetime.date(2023, 9, 1),
            meter=self.meter,
            application=meter_readings_application,
            cpo=self.cpo,
            enr_ratio=0.25,
            operating_unit="FR001",
        )

        meter_reading3 = ElecMeterReading.objects.create(
            extracted_energy=8900,
            reading_date=datetime.date(2023, 9, 1),
            meter=self.meter2,
            application=meter_readings_application,
            cpo=self.cpo,
            enr_ratio=0.25,
            operating_unit="FR002",
        )
        return meter_readings_application, [meter_reading1, meter_reading2, meter_reading3]

    def test_accept_application(self):
        application, meter_readings = self.create_application()
        assert application.status == ElecChargePointApplication.PENDING

        # create sample
        assert application.audit_sample.first() is None
        response = self.client.post(
            reverse("elec-admin-audit-meter-readings-generate-sample"),
            {
                "application_id": application.id,
                "entity_id": self.admin.id,
                "percentage": 10,
            },
        )
        assert response.status_code == 200
        data = response.json()["data"]

        assert len(data["charge_points"]) == 1
        assert application.status == ElecChargePointApplication.PENDING
        audit_sample = application.audit_sample.first()
        assert audit_sample is not None
        assert audit_sample.status == ElecAuditSample.IN_PROGRESS

        # force accept without audit
        response = self.client.post(
            reverse("elec-admin-audit-meter-readings-accept-application"),
            {
                "application_id": application.id,
                "entity_id": self.admin.id,
                "force_validation": "true",
            },
        )

        assert response.status_code == 200
        assert response.json() == {"status": "success"}

        application.refresh_from_db()
        assert application.status == ElecChargePointApplication.ACCEPTED

        # audit_sample should be marked as audited
        audit_sample.refresh_from_db()
        assert audit_sample.status == ElecAuditSample.AUDITED

        # provision certificate should have been created
        certificates = ElecProvisionCertificate.objects.filter(cpo=self.cpo, quarter=3, year=2023)

        assert len(certificates) == 2
        # renewable_energy is now calculated via ElecMeterReadingVirtual:
        # (current_index - prev_index) * enr_ratio
        # meter_reading1: (1234 - 1000.123) * 0.25 = 58.46925
        # meter_reading2: (8900 - 1234) * 0.25 = 1916.5
        # meter_reading3: (8900 - 1000.123) * 0.25 = 1974.96925
        # grouped by operating_unit (first 5 chars of charge_point_id):
        # ABCDE: 58.46925 + 1916.5 = 1974.96925 kWh = 1.97496925 MWh
        # FGX10: 1974.96925 kWh = 1.97496925 MWh
        assert certificates.count() == 2
        assert all(certificate.enr_ratio == 0.25 for certificate in certificates)

    @patch("elec.api.admin.audit.meter_readings.accept_application.send_mail")
    def test_accept_application_groups_by_operating_unit_and_ratio(self, send_mail):
        """Test that the application correctly groups meter readings by operating unit and ENR ratio."""
        application, meter_readings = self.create_application()
        meter_readings[1].enr_ratio = 0.3
        meter_readings[1].save(update_fields=["enr_ratio"])

        response = self.client.post(
            reverse("elec-admin-audit-meter-readings-accept-application"),
            {"application_id": application.id, "entity_id": self.admin.id, "force_validation": "true"},
        )

        self.assertEqual(response.status_code, 200)
        application.refresh_from_db()
        self.assertEqual(application.status, ElecMeterReadingApplication.ACCEPTED)
        certificates = ElecProvisionCertificate.objects.filter(cpo=self.cpo)
        self.assertEqual(certificates.count(), 3)
        self.assertAlmostEqual(certificates.get(operating_unit="FR001", enr_ratio=0.25).energy_amount, 0.05846925)
        self.assertAlmostEqual(certificates.get(operating_unit="FR001", enr_ratio=0.3).energy_amount, 2.2998)
        self.assertAlmostEqual(certificates.get(operating_unit="FR002", enr_ratio=0.25).energy_amount, 1.97496925)
        self.assertIn("4333.24 kWh", send_mail.call_args.kwargs["message"])

    def test_accept_application_fails_if_ratio_is_missing(self):
        """Test that the application fails if any meter reading is missing an ENR ratio."""
        application, meter_readings = self.create_application()
        meter_readings[0].enr_ratio = None
        meter_readings[0].save(update_fields=["enr_ratio"])

        with self.assertLogs("django.request", level="ERROR"):
            with self.assertRaisesMessage(ValueError, "Missing ENR ratio"):
                self.client.post(
                    reverse("elec-admin-audit-meter-readings-accept-application"),
                    {"application_id": application.id, "entity_id": self.admin.id, "force_validation": "true"},
                )

        application.refresh_from_db()
        self.assertEqual(application.status, ElecMeterReadingApplication.PENDING)
        self.assertFalse(ElecProvisionCertificate.objects.filter(cpo=self.cpo).exists())

    def test_accept_application_allows_different_ratios_in_different_groups(self):
        """Test that the application correctly handles different ENR ratios for different operating units."""
        application, meter_readings = self.create_application()
        meter_readings[2].enr_ratio = 0.3
        meter_readings[2].save(update_fields=["enr_ratio"])

        response = self.client.post(
            reverse("elec-admin-audit-meter-readings-accept-application"),
            {"application_id": application.id, "entity_id": self.admin.id, "force_validation": "true"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(ElecProvisionCertificate.objects.get(operating_unit="FR001").enr_ratio, 0.25)
        self.assertEqual(ElecProvisionCertificate.objects.get(operating_unit="FR002").enr_ratio, 0.3)

import datetime

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from rest_framework import status

from core.models import Entity, UserRights
from core.tests_utils import FiltersActionTestMixin, PermissionTestMixin, setup_current_user
from elec.models.elec_certificate_readjustment import ElecCertificateReadjustment
from elec.models.elec_provision_certificate import ElecProvisionCertificate
from elec.models.elec_transfer_certificate import ElecTransferCertificate
from elec.permissions import (
    HasCpoRights,
    HasCpoWriteRights,
    HasElecAdminRights,
    HasElecOperatorRights,
    HasElecOperatorWriteRights,
    HasElecTransferAdminRights,
)
from elec.services.certificate_balance import get_certificate_balance
from elec.views import ProvisionCertificateViewSet, TransferCertificateViewSet
from transactions.models import YearConfig


class ImportProvisionCertificatesTest(TestCase):
    def setUp(self):
        self.admin = Entity.objects.create(name="Admin", entity_type=Entity.ADMIN, has_elec=True)
        self.cpo = Entity.objects.create(name="CPO", entity_type=Entity.CPO, has_elec=True)
        setup_current_user(self, "admin@carbure.local", "Admin", "password", [(self.admin, UserRights.ADMIN)], is_staff=True)

    def import_certificates(self, rows):
        content = "cpo;quarter;year;operating_unit;energy_amount\n" + rows
        return self.client.post(
            reverse("provision-certificates-import-certificates"),
            {
                "entity_id": self.admin.id,
                "file": SimpleUploadedFile("certificates.csv", content.encode(), content_type="text/csv"),
            },
        )

    def test_import_uses_each_certificate_year_config(self):
        "Test that importing certificates uses the renewable share from the corresponding year config"
        YearConfig.objects.create(year=2023, renewable_share=25)
        YearConfig.objects.create(year=2024, renewable_share=30)

        response = self.import_certificates("CPO;1;2023;FR001;10\nCPO;2;2024;FR002;20\n")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(ElecProvisionCertificate.objects.get(year=2023).enr_ratio, 0.25)
        self.assertEqual(ElecProvisionCertificate.objects.get(year=2024).enr_ratio, 0.3)

    def test_import_creates_certificates_with_correct_data(self):
        "Test that importing certificates creates the correct ElecProvisionCertificate instances"
        YearConfig.objects.create(year=2023, renewable_share=25)

        response = self.import_certificates("CPO;1;2023;FR001;10\n")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        cert = ElecProvisionCertificate.objects.get(year=2023)
        self.assertEqual(cert.cpo, self.cpo)
        self.assertEqual(cert.quarter, 1)
        self.assertEqual(cert.operating_unit, "FR001")
        self.assertEqual(cert.energy_amount, 10)
        self.assertEqual(cert.enr_ratio, 0.25)
        self.assertEqual(cert.source, ElecProvisionCertificate.MANUAL)


class TransferCertificatePermissionsTest(TestCase, PermissionTestMixin):
    def setUp(self):
        self.cpo = Entity.objects.create(name="CPO", entity_type=Entity.CPO, has_elec=True)
        self.operator = Entity.objects.create(
            name="Operator",
            entity_type=Entity.OPERATOR,
            has_elec=True,
            is_tiruert_liable=True,
        )
        self.user = setup_current_user(
            self,
            "readonly@carbure.local",
            "Read-only user",
            "gogogo",
            [(self.cpo, UserRights.RO), (self.operator, UserRights.RO)],
        )

    def create_transfer(self):
        return ElecTransferCertificate.objects.create(
            supplier=self.cpo,
            client=self.operator,
            transfer_date=datetime.date(2026, 1, 1),
            energy_amount=100,
        )

    def test_permissions(self):
        read_permissions = [(HasCpoRights | HasElecOperatorRights | HasElecAdminRights | HasElecTransferAdminRights)()]
        self.assertViewPermissions(
            TransferCertificateViewSet,
            [
                (["list", "retrieve", "filters", "export_to_excel"], read_permissions),
                (["accept", "reject"], [HasElecOperatorWriteRights()]),
                (["cancel"], [HasCpoWriteRights()]),
            ],
        )

    def test_read_only_user_cannot_accept_reject_or_cancel_transfer_certificate(self):
        actions = [
            ("accept", self.operator, {"used_in_tiruert": "false"}),
            ("reject", self.operator, {"comment": "Rejected"}),
            ("cancel", self.cpo, {}),
        ]

        for action, entity, data in actions:
            with self.subTest(action=action):
                transfer = self.create_transfer()
                response = self.client.post(
                    reverse(f"transfer-certificates-{action}", kwargs={"id": transfer.id}),
                    {"entity_id": entity.id, **data},
                )

                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
                transfer.refresh_from_db()
                self.assertEqual(transfer.status, ElecTransferCertificate.PENDING)


class ElecCPOTest(TestCase, FiltersActionTestMixin):
    def setUp(self):
        self.cpo = Entity.objects.create(
            name="CPO",
            entity_type=Entity.CPO,
            has_elec=True,
        )

        self.operator = Entity.objects.create(
            name="PRODUCER",
            entity_type=Entity.PRODUCER,
            has_elec=True,
            is_tiruert_liable=True,
        )

        self.user = setup_current_user(
            self,
            "tester@carbure.local",
            "Tester",
            "gogogo",
            [(self.cpo, "RW")],
        )

        self.prov1 = ElecProvisionCertificate.objects.create(
            cpo=self.cpo,
            quarter=4,
            year=2022,
            operating_unit="XYZ",
            energy_amount=4000,
            source=ElecProvisionCertificate.MANUAL,
        )
        self.prov2 = ElecProvisionCertificate.objects.create(
            cpo=self.cpo,
            quarter=1,
            year=2023,
            operating_unit="ABCD",
            energy_amount=1000,
            source=ElecProvisionCertificate.MANUAL,
        )
        self.prov3 = ElecProvisionCertificate.objects.create(
            cpo=self.cpo,
            quarter=2,
            year=2023,
            operating_unit="DCBA",
            energy_amount=2000,
            source=ElecProvisionCertificate.METER_READINGS,
        )

    def test_transfer_provision_certificate_pile_poil(self):
        self.assertEqual(get_certificate_balance(self.cpo), 7000)

        self.client.post(
            reverse("provision-certificates-transfer"),
            {
                "entity_id": self.cpo.id,
                "energy_amount": 500,
                "client": self.operator.id,
            },
        )

        transfer_cert = ElecTransferCertificate.objects.all().first()
        self.assertEqual(transfer_cert.energy_amount, 500)
        self.assertEqual(transfer_cert.supplier_id, self.cpo.id)
        self.assertEqual(transfer_cert.client_id, self.operator.id)

        self.assertEqual(get_certificate_balance(self.cpo), 6500)

    def test_transfer_provision_certificate_too_much(self):
        response = self.client.post(
            reverse("provision-certificates-transfer"),
            {
                "entity_id": self.cpo.id,
                "energy_amount": 10000,
                "client": self.operator.id,
            },
        )

        assert response.status_code == 400
        assert response.json()["detail"] == "NOT_ENOUGH_ENERGY"

        transfer_cert_count = ElecTransferCertificate.objects.count()
        assert transfer_cert_count == 0

    def test_cancel_transfer_certificate(self):
        self.assertEqual(get_certificate_balance(self.cpo), 7000)

        self.client.post(
            reverse("provision-certificates-transfer"),
            {
                "entity_id": self.cpo.id,
                "energy_amount": 1500,
                "client": self.operator.id,
            },
        )

        self.assertEqual(get_certificate_balance(self.cpo), 5500)

        transfer = ElecTransferCertificate.objects.last()
        self.assertEqual(transfer.energy_amount, 1500)

        self.client.post(
            reverse("transfer-certificates-cancel", kwargs={"id": transfer.id}),
            {"entity_id": self.cpo.id},
        )

        self.assertEqual(get_certificate_balance(self.cpo), 7000)

    def test_certificate_years(self):
        response = self.client.get(
            reverse("elec-certificates-years"),
            {
                "entity_id": self.cpo.id,
            },
        )

        json = response.json()
        assert json == [2022, 2023]

    def test_provision_certificate_filter(self):
        self.assertFilters(
            ProvisionCertificateViewSet,
            {
                "cpo": [self.cpo.name],
                "operating_unit": ["ABCD", "DCBA", "XYZ"],
                "quarter": [1, 2, 4],
                "source": [ElecProvisionCertificate.MANUAL, ElecProvisionCertificate.METER_READINGS],
                "year": [2022, 2023],
            },
            entity=self.cpo,
            ignore=["order_by"],
        )

    def test_provision_certificates(self):
        response = self.client.get(
            reverse("provision-certificates-list"),
            {
                "entity_id": self.cpo.id,
                "year": 2022,
                "operating_unit": "XYZ",
                "from_idx": 0,
                "limit": 10,
            },
        )

        assert response.status_code == 200
        json = response.json()

        assert json["count"] == 1
        assert json["results"][0]["operating_unit"] == "XYZ"

    def test_transfer_certificate_filter(self):
        ElecTransferCertificate.objects.create(
            supplier=self.cpo,
            client=self.operator,
            energy_amount=1000,
            transfer_date=datetime.datetime(year=2023, month=6, day=2),
        )

        self.assertFilters(
            TransferCertificateViewSet,
            {
                "status": [ElecTransferCertificate.PENDING],
                "year": [2023],
                "month": [6],
                "cpo": [self.cpo.name],
                "operator": [self.operator.name],
                "used_in_tiruert": [False],
            },
            entity=self.cpo,
            ignore=["order_by"],
        )

    def test_transfer_certificates(self):
        ElecTransferCertificate.objects.create(
            supplier=self.cpo,
            status="PENDING",
            client=self.operator,
            energy_amount=1000,
            transfer_date=datetime.datetime(year=2023, month=6, day=2),
        )

        response = self.client.get(
            reverse("transfer-certificates-list"),
            {
                "entity_id": self.cpo.id,
                "year": 2022,
                "from_idx": 0,
                "limit": 10,
            },
        )

        assert response.status_code == 200
        json = response.json()

        assert json["count"] == 0

        response = self.client.get(
            reverse("transfer-certificates-list"),
            {
                "entity_id": self.cpo.id,
                "year": 2023,
                "status": "PENDING",
                "from_idx": 0,
                "limit": 10,
            },
        )

        assert response.status_code == 200
        json = response.json()

        assert json["count"] == 1
        assert json["results"][0]["supplier"]["name"] == self.cpo.name

    def test_transfer_provision_certificate_readjustement_flag(self):
        ElecCertificateReadjustment.objects.create(
            cpo=self.cpo,
            year=2024,
            energy_amount=500,  # MWh
            enr_ratio=0.25,
            error_source=ElecCertificateReadjustment.METER_READINGS,
        )

        readjustment_entity = Entity.objects.create(
            name="READJUSTMENT",
            entity_type=Entity.EXTERNAL_ADMIN,
        )

        with self.settings(ELEC_READJUSTMENT_ENTITY=readjustment_entity.name):
            response = self.client.post(
                reverse("provision-certificates-transfer"),
                {
                    "entity_id": self.cpo.id,
                    "energy_amount": 1000,
                    "is_readjustment": True,
                },
            )

            # not working because too much energy compared to what's asked
            assert response.status_code == 400

            response = self.client.post(
                reverse("provision-certificates-transfer"),
                {
                    "entity_id": self.cpo.id,
                    "energy_amount": 500,
                    "is_readjustment": True,
                },
            )

            assert response.status_code == 200

            response = self.client.post(
                reverse("provision-certificates-transfer"),
                {
                    "entity_id": self.cpo.id,
                    "energy_amount": 1,
                    "is_readjustment": True,
                },
            )

            # not working because it was already readjusted
            assert response.status_code == 400

        self.prov1.refresh_from_db()
        self.prov2.refresh_from_db()
        self.prov3.refresh_from_db()

        transfer_cert = ElecTransferCertificate.objects.all().first()
        assert transfer_cert.status == ElecTransferCertificate.ACCEPTED
        assert transfer_cert.energy_amount == 500
        assert transfer_cert.supplier_id == self.cpo.id
        assert transfer_cert.client_id == readjustment_entity.id
        assert transfer_cert.is_readjustment is True

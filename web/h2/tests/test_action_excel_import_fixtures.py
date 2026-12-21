from datetime import date
from decimal import Decimal
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework.test import APITestCase

from core.models import Entity, StoredFile
from core.models.certificate import GenericCertificate
from core.tests_utils import setup_current_user
from h2.factories.h2_station import H2StationFactory
from traceability.factories import MaterialFactory
from traceability.models import Action, ActionStatus, Industry, Tag
from transactions.factories.certificate import GenericCertificateFactory

FIXTURES_DIR = Path(__file__).with_name("fixtures")


class H2ActionExcelImportFixtureTest(APITestCase):
    fixtures = ["json/countries.json"]

    def setUp(self):
        self.entity = Entity.objects.create(name="HRS", entity_type=Entity.HRS)
        setup_current_user(self, "tester@carbure.local", "Tester", "password", [(self.entity, "RW")])
        for code, name in (("BIO-H2", "Bio-H2"), ("H2-RFNBO", "Hydrogène RFNBO")):
            MaterialFactory(code=code, name=name, tags=[(Tag.INDUSTRY, Industry.H2)])
        for name in ("Station H2 Lyon", "Station H2 Paris"):
            H2StationFactory.create(name=name, created_by=self.entity)
        for number in range(1, 4):
            GenericCertificateFactory.create(
                certificate_id=f"DEMO-CERTIFHY-{number:03}",
                certificate_type=GenericCertificate.CERTIFHY,
            )

    def _import_fixture(self, filename):
        uploaded = SimpleUploadedFile(
            filename,
            (FIXTURES_DIR / filename).read_bytes(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        return self.client.post(
            reverse("traceability-action-import-actions"),
            {"file": uploaded},
            query_params={"entity_id": self.entity.id, "industry": Industry.H2},
            format="multipart",
        )

    def test_import_valid_fixture_creates_six_pending_consumptions(self):
        response = self._import_fixture("lots_h2_valides.xlsx")

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["rows_imported"], 6)
        actions = list(Action.objects.order_by("pos_id"))
        self.assertEqual(len(actions), 6)
        expected = [
            ("250", "0.75", "Station H2 Lyon", "Bio-H2", "001", ""),
            ("250", "2", "Station H2 Paris", "Hydrogène RFNBO", "002", Action.PIPELINE),
            ("125.125", "2", "Station H2 Lyon", "Bio-H2", "003", Action.RAILROAD),
            ("374.875", "2", "Station H2 Paris", "Bio-H2", "003", Action.RAILROAD),
            ("0.001", "0.75", "Station H2 Paris", "Hydrogène RFNBO", "001", ""),
            ("500", "0", "Station H2 Lyon", "Bio-H2", "001", Action.PIPELINE),
        ]
        stored_file = StoredFile.objects.get(entity=self.entity)
        self.assertEqual(stored_file.name, "lots_h2_valides.xlsx")
        for number, (action, values) in enumerate(zip(actions, expected), start=1):
            quantity, etd, station, material, certificate, shipping_method = values
            with self.subTest(pos_id=action.pos_id):
                self.assertEqual(action.pos_id, f"POS-TEST-20261221-{number:03}")
                self.assertEqual(action.type, Action.CONSUME)
                self.assertEqual(action.status, ActionStatus.PENDING)
                self.assertEqual(action.industry, Industry.H2)
                self.assertEqual(action.holder, self.entity)
                self.assertEqual(action.quantity, Decimal(quantity))
                self.assertEqual(action.etd, Decimal(etd))
                self.assertEqual(action.site.name, station)
                self.assertEqual(action.material.name, material)
                self.assertEqual(action.certificate.certificate_id, f"DEMO-CERTIFHY-{certificate}")
                self.assertEqual(action.shipping_method, shipping_method)
                self.assertEqual(action.working_date, date(2026, 11, 1))
                self.assertEqual(action.file, stored_file)

    def test_import_invalid_fixture_reports_each_error_without_creating_actions(self):
        response = self._import_fixture("lots_h2_avec_erreurs.xlsx")

        self.assertEqual(response.status_code, 400, response.data)
        self.assertFalse(Action.objects.exists())
        self.assertFalse(ActionStatus.objects.exists())
        self.assertFalse(StoredFile.objects.filter(entity=self.entity).exists())
        expected_fields = [
            "lot_id",
            "pos_id",
            "lot_quantity",
            "producer",
            "certificate",
            "material",
            "ei",
            "ep",
            "consumed_on_production_site",
            "shipping_method",
            "shipping_distance_max",
            "shipping_distance_max",
            "shipping_distance_max",
            "shipping_mass",
            "shipping_fuel_type",
            "shipping_date",
            "shipping_date",
            "etd1",
            "etd1",
            "etd2",
            "etd2",
            "site",
            "working_date",
            "quantity",
            "quantity",
            "eu",
            "eccs",
            "pos_id",
            "lot_quantity",
            "shipping_fuel_type",
            "consumed_on_production_site",
        ]
        self.assertEqual(response.data["total_errors"], 31)
        self.assertEqual(response.data["total_rows_processed"], 31)
        errors = response.data["validation_errors"]
        self.assertEqual(len(errors), 31)
        self.assertEqual([error["row"] for error in errors], list(range(3, 34)))
        for error, field in zip(errors, expected_fields):
            with self.subTest(row=error["row"], field=field):
                self.assertEqual(set(error["errors"]), {field})
                self.assertTrue(error["errors"][field])

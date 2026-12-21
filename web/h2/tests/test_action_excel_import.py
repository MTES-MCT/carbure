from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework.test import APITestCase

from core.models import Entity
from core.models.certificate import GenericCertificate
from core.tests_utils import setup_current_user
from h2.factories.h2_station import H2StationFactory
from h2.handlers.action import H2ActionHandler
from h2.serializers.action_excel_import import H2ActionExcelImportSerializer
from h2.tests.excel import filled_h2_template
from traceability.factories import MaterialFactory
from traceability.models import Action, ActionStatus, Industry, Tag
from traceability.services.excel_parser import parse_file
from transactions.factories.certificate import GenericCertificateFactory
from transactions.models.site import Site


class H2ActionExcelImportViewTest(APITestCase):
    fixtures = ["json/countries.json"]

    def setUp(self):
        self.entity = Entity.objects.create(name="HRS", entity_type=Entity.HRS)
        setup_current_user(self, "tester@carbure.local", "Tester", "password", [(self.entity, "RW")])
        self.url = reverse("traceability-action-import-actions")
        self.material = MaterialFactory(code="H2-GASE", name="Hydrogène gazeux", tags=[(Tag.INDUSTRY, Industry.H2)])
        self.station = H2StationFactory.create(created_by=self.entity)
        self.non_h2_station = Site.objects.create(
            name="EFS",
            site_type=Site.EFS,
            created_by=self.entity,
        )
        self.certificate = GenericCertificateFactory.create(
            certificate_id="CHY-001",
            certificate_type=GenericCertificate.CERTIFHY,
        )
        self.non_h2_certificate = GenericCertificateFactory.create(
            certificate_id="ISCC-001",
            certificate_type=GenericCertificate.ISCC,
        )

    def _post(self, buffer):
        uploaded = SimpleUploadedFile(
            "import.xlsx",
            buffer.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        return self.client.post(
            self.url,
            {"file": uploaded},
            query_params={"entity_id": self.entity.id, "industry": Industry.H2},
            format="multipart",
        )

    def test_import_creates_pending_consumption_and_sums_etd1_and_etd2(self):
        response = self._post(
            filled_h2_template(
                pos_id="H2-001",
                material_name=self.material.name,
                site_name=self.station.name,
                certificate_id=self.certificate.certificate_id,
            )
        )

        self.assertEqual(response.status_code, 201)
        action = Action.objects.get(pos_id="H2-001")
        self.assertEqual(action.type, Action.CONSUME)
        self.assertEqual(action.status, ActionStatus.PENDING)
        self.assertEqual(action.etd, Decimal("2.000"))

    def test_import_sums_etd1_and_etd2_with_their_decimals(self):
        response = self._post(
            filled_h2_template(
                pos_id="H2-001",
                material_name=self.material.name,
                site_name=self.station.name,
                certificate_id=self.certificate.certificate_id,
                etd1=Decimal("1.2345678912"),
                etd2=Decimal("0.0000000001"),
            )
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(Action.objects.get(pos_id="H2-001").etd, Decimal("1.2345678913"))

    def test_import_truncates_excel_float_noise_on_etd1(self):
        response = self._post(
            filled_h2_template(
                pos_id="H2-001",
                material_name=self.material.name,
                site_name=self.station.name,
                certificate_id=self.certificate.certificate_id,
                etd1=15.339000000000002,
                etd2=Decimal("1.331"),
            )
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(Action.objects.get(pos_id="H2-001").etd, Decimal("16.670"))

    def test_import_rejects_missing_h2_extra_fields(self):
        for field in ("lot_id", "lot_quantity", "producer", "consumed_on_production_site", "etd2"):
            with self.subTest(field=field):
                response = self._post(
                    filled_h2_template(
                        pos_id="H2-001",
                        material_name=self.material.name,
                        site_name=self.station.name,
                        certificate_id=self.certificate.certificate_id,
                        **{field: ""},
                    )
                )

                self.assertEqual(response.status_code, 400)
                self.assertEqual(Action.objects.count(), 0)
                self.assertTrue(any(field in row["errors"] for row in response.data["validation_errors"]))

    def test_import_rejects_invalid_consumed_on_production_site(self):
        response = self._post(
            filled_h2_template(
                pos_id="H2-001",
                material_name=self.material.name,
                site_name=self.station.name,
                certificate_id=self.certificate.certificate_id,
                consumed_on_production_site="Peut-être",
            )
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Action.objects.count(), 0)
        self.assertTrue(any("consumed_on_production_site" in row["errors"] for row in response.data["validation_errors"]))

    def test_import_requires_shipping_when_not_consumed_on_production_site(self):
        for field in ("shipping_method", "shipping_distance_max", "shipping_date", "etd1"):
            with self.subTest(field=field):
                response = self._post(
                    filled_h2_template(
                        pos_id="H2-001",
                        material_name=self.material.name,
                        site_name=self.station.name,
                        certificate_id=self.certificate.certificate_id,
                        **{field: None},
                    )
                )

                self.assertEqual(response.status_code, 400)
                self.assertEqual(Action.objects.count(), 0)
                self.assertTrue(any(field in row["errors"] for row in response.data["validation_errors"]))

    def test_import_requires_shipping_fuel_type_when_road_transport(self):
        response = self._post(
            filled_h2_template(
                pos_id="H2-001",
                material_name=self.material.name,
                site_name=self.station.name,
                certificate_id=self.certificate.certificate_id,
                shipping_method="Transport routier",
                shipping_fuel_type=None,
            )
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Action.objects.count(), 0)
        self.assertTrue(any("shipping_fuel_type" in row["errors"] for row in response.data["validation_errors"]))

    def test_import_allows_blank_shipping_fuel_type_when_not_road(self):
        response = self._post(
            filled_h2_template(
                pos_id="H2-001",
                material_name=self.material.name,
                site_name=self.station.name,
                certificate_id=self.certificate.certificate_id,
                shipping_method="Pipeline",
                shipping_fuel_type=None,
            )
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Action.objects.count(), 1)

    def test_import_rejects_invalid_shipping_fuel_type(self):
        response = self._post(
            filled_h2_template(
                pos_id="H2-001",
                material_name=self.material.name,
                site_name=self.station.name,
                certificate_id=self.certificate.certificate_id,
                shipping_fuel_type="Kérosène",
            )
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Action.objects.count(), 0)
        self.assertTrue(any("shipping_fuel_type" in row["errors"] for row in response.data["validation_errors"]))

    def test_import_allows_blank_shipping_when_consumed_on_production_site(self):
        import_serializer = H2ActionExcelImportSerializer(context={"handler": H2ActionHandler()})
        rows = parse_file(
            filled_h2_template(
                pos_id="H2-001",
                material_name=self.material.name,
                site_name=self.station.name,
                certificate_id=self.certificate.certificate_id,
                consumed_on_production_site="Oui",
                shipping_method="Transport routier",
                shipping_distance_max=None,
                shipping_date=None,
                shipping_fuel_type=None,
                etd1=None,
            ),
            import_serializer.excel_fields,
            import_serializer.template_title,
        )
        serializer = H2ActionExcelImportSerializer(
            data=rows,
            many=True,
            context={"handler": H2ActionHandler(), "entity": self.entity},
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_import_rejects_material_from_another_industry(self):
        MaterialFactory(code="BIO-WOOD", name="Bois", tags=[(Tag.INDUSTRY, Industry.SOLID_BIOMASS)])

        response = self._post(
            filled_h2_template(
                pos_id="H2-001",
                material_name="Bois",
                site_name=self.station.name,
                certificate_id=self.certificate.certificate_id,
            )
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Action.objects.count(), 0)
        self.assertTrue(response.data["validation_errors"])

    def test_import_rejects_site_from_another_industry(self):
        response = self._post(
            filled_h2_template(
                pos_id="H2-001",
                material_name=self.material.name,
                site_name=self.non_h2_station.name,
                certificate_id=self.certificate.certificate_id,
            )
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Action.objects.count(), 0)
        self.assertTrue(response.data["validation_errors"])

    def test_import_rejects_certificate_from_another_scheme(self):
        response = self._post(
            filled_h2_template(
                pos_id="H2-001",
                material_name=self.material.name,
                site_name=self.station.name,
                certificate_id=self.non_h2_certificate.certificate_id,
            )
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Action.objects.count(), 0)
        self.assertTrue(response.data["validation_errors"])

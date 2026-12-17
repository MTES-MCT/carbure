from datetime import date
from decimal import Decimal
from io import BytesIO
from logging import getLogger
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from openpyxl import load_workbook
from rest_framework import serializers
from rest_framework.test import APITestCase

from core.models import Entity, StoredFile
from core.tests_utils import assert_object_contains_data, setup_current_user
from traceability.factories import MaterialFactory
from traceability.handlers.registry import ACTION_HANDLERS
from traceability.models import Action, Industry
from traceability.models.action_status import ActionStatus
from traceability.services.action_excel_import import ACTION_IMPORT_UPLOAD_DIR
from traceability.services.excel_template import generate_template
from traceability.tests.excel import GenericActionImportSerializer, GenericExcelHandler, filled_generic_template
from traceability.views.mixins.excel_import import ExcelImportActionMixinErrors
from transactions.factories.certificate import GenericCertificateFactory
from transactions.models import Site


class ActionExcelImportViewTest(APITestCase):
    fixtures = ["json/countries.json"]

    def setUp(self):
        self.handler_patch = patch.dict(ACTION_HANDLERS, {Industry.H2: GenericExcelHandler})
        self.handler_patch.start()
        self.addCleanup(self.handler_patch.stop)

        self.entity = Entity.objects.create(name="Opérateur", entity_type=Entity.OPERATOR)
        self.user = setup_current_user(self, "tester@carbure.local", "Tester", "password", [(self.entity, "RW")])
        self.url = reverse("traceability-action-import-actions")
        self.material = MaterialFactory(code="MAT-001", name="Matière", lhv=Decimal("120"), density=Decimal("0.8"))
        self.site = Site.objects.create(name="Site", site_type=Site.EFS, created_by=self.entity)
        self.certificate = GenericCertificateFactory.create(certificate_id="CERT-001")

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

    def test_import_requires_an_industry_serializer(self):
        with patch.object(GenericExcelHandler, "excel_import_serializer_class", None):
            response = self._post(BytesIO(b"unused"))

        self.assertEqual(response.status_code, 405)
        self.assertEqual(Action.objects.count(), 0)
        self.assertEqual(StoredFile.objects.count(), 0)

    def test_import_requires_a_file(self):
        response = self.client.post(
            self.url,
            {},
            query_params={"entity_id": self.entity.id, "industry": Industry.H2},
            format="multipart",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("file", response.data)
        self.assertEqual(StoredFile.objects.count(), 0)

    def test_import_rejects_an_unreadable_workbook(self):
        response = self._post(BytesIO(b"invalid"))

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data, {"error": ExcelImportActionMixinErrors.INVALID_FILE})
        self.assertEqual(Action.objects.count(), 0)
        self.assertEqual(StoredFile.objects.count(), 0)

    def test_import_rejects_empty_file(self):
        serializer = GenericActionImportSerializer(context={"handler": GenericExcelHandler()})
        file_handle = generate_template(serializer.excel_fields, serializer.template_title)
        buffer = BytesIO(file_handle.read())
        file_handle.close()

        response = self._post(buffer)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Action.objects.count(), 0)
        self.assertEqual(StoredFile.objects.count(), 0)
        self.assertEqual(response.data, {"error": ExcelImportActionMixinErrors.EMPTY_FILE})

    def test_import_rejects_missing_header_before_row_validation(self):
        serializer = GenericActionImportSerializer(context={"handler": GenericExcelHandler()})
        file_handle = generate_template(serializer.excel_fields, serializer.template_title)
        workbook = load_workbook(file_handle)
        file_handle.close()
        workbook["Import actions H2"].delete_cols(1)
        buffer = BytesIO()
        workbook.save(buffer)
        workbook.close()

        response = self._post(buffer)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data, {"error": ExcelImportActionMixinErrors.INVALID_FILE})
        self.assertEqual(Action.objects.count(), 0)
        self.assertEqual(StoredFile.objects.count(), 0)

    def test_import_errors_retain_excel_row_numbers(self):
        buffer = filled_generic_template(
            material_name=self.material.name,
            site_name=self.site.name,
            certificate_id=self.certificate.certificate_id,
        )
        workbook = load_workbook(buffer)
        sheet = workbook["Import actions H2"]
        for column in range(1, sheet.max_column + 1):
            sheet.cell(5, column, sheet.cell(3, column).value)
        sheet.cell(5, 1).value = "ACT-002"
        output = BytesIO()
        workbook.save(output)
        workbook.close()

        response = self._post(output)

        self.assertEqual(response.status_code, 400)
        self.assertEqual([error["row"] for error in response.data["validation_errors"]], [4])
        self.assertEqual(response.data["total_errors"], 1)
        self.assertEqual(response.data["total_rows_processed"], 3)
        self.assertEqual(Action.objects.count(), 0)
        self.assertEqual(StoredFile.objects.count(), 0)

    def test_import_errors_without_a_hint_row(self):
        class NoHintImportSerializer(GenericActionImportSerializer):
            pos_id = serializers.CharField(label="POS", max_length=3)

            class Meta(GenericActionImportSerializer.Meta):
                fields = ["pos_id"]

        definition = NoHintImportSerializer()
        workbook = load_workbook(generate_template(definition.excel_fields, definition.template_title))
        workbook[definition.template_title].cell(2, 1, "TOO-LONG")
        buffer = BytesIO()
        workbook.save(buffer)
        workbook.close()

        with patch.object(GenericExcelHandler, "excel_import_serializer_class", NoHintImportSerializer):
            response = self._post(buffer)

        self.assertEqual(response.status_code, 400)
        self.assertEqual([error["row"] for error in response.data["validation_errors"]], [2])
        self.assertEqual(response.data["total_errors"], 1)
        self.assertEqual(response.data["total_rows_processed"], 1)
        self.assertEqual(StoredFile.objects.count(), 0)

    def test_import_rejects_duplicate_pos_ids(self):
        buffer = filled_generic_template(
            material_name=self.material.name,
            site_name=self.site.name,
            certificate_id=self.certificate.certificate_id,
        )
        workbook = load_workbook(buffer)
        sheet = workbook["Import actions H2"]
        for column in range(1, sheet.max_column + 1):
            sheet.cell(4, column, sheet.cell(3, column).value)
        output = BytesIO()
        workbook.save(output)
        workbook.close()

        response = self._post(output)

        self.assertEqual(response.status_code, 400)
        self.assertEqual([error["row"] for error in response.data["validation_errors"]], [3, 4])
        self.assertTrue(all("pos_id" in error["errors"] for error in response.data["validation_errors"]))
        self.assertEqual(response.data["total_errors"], 2)
        self.assertEqual(response.data["total_rows_processed"], 2)
        self.assertEqual(Action.objects.count(), 0)
        self.assertEqual(StoredFile.objects.count(), 0)

    def test_import_creates_an_init_action_for_the_entity(self):
        response = self._post(
            filled_generic_template(
                material_name=self.material.name,
                site_name=self.site.name,
                certificate_id=self.certificate.certificate_id,
            )
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["rows_imported"], 1)

        action = Action.objects.get(pos_id="ACT-001")
        self.assertTrue(action.carbure_id.startswith(f"C{action.created_at.year}-{action.industry}-"))
        assert_object_contains_data(
            self,
            action,
            {
                "holder": self.entity,
                "industry": Industry.H2,
                "type": Action.CONSUME,
                "material": self.material,
                "certificate": self.certificate,
                "site_id": self.site.id,
                "shipping_method": Action.ROAD,
                "shipping_date": date(2026, 1, 15),
                "working_date": date(2026, 2, 1),
                "etd": Decimal("0.000"),
                "status": ActionStatus.PENDING,
            },
        )

        stored_file = StoredFile.objects.get()
        self.assertEqual(action.file_id, stored_file.id)
        self.assertEqual(stored_file.name, "import.xlsx")
        self.assertEqual(stored_file.entity, self.entity)
        self.assertEqual(stored_file.user, self.user)
        self.assertTrue(stored_file.url.name.startswith(f"{ACTION_IMPORT_UPLOAD_DIR}/{self.entity.id}/"))
        self.assertTrue(stored_file.url.name.endswith(".xlsx"))

    def test_import_uses_the_industry_serializer_type_and_initial_status(self):
        class TransferImportSerializer(GenericActionImportSerializer):
            class Meta(GenericActionImportSerializer.Meta):
                initial_status = ActionStatus.CREATED

            def validate(self, attrs):
                attrs = super().validate(attrs)
                attrs["type"] = Action.TRANSFER
                return attrs

        with patch.object(GenericExcelHandler, "excel_import_serializer_class", TransferImportSerializer):
            response = self._post(
                filled_generic_template(
                    material_name=self.material.name,
                    site_name=self.site.name,
                    certificate_id=self.certificate.certificate_id,
                )
            )

        self.assertEqual(response.status_code, 201)
        action = Action.objects.get(pos_id="ACT-001")
        self.assertEqual(action.type, Action.TRANSFER)
        self.assertEqual(action.status, ActionStatus.CREATED)

    def test_import_accepts_shipping_date_as_day_month_year(self):
        response = self._post(
            filled_generic_template(
                material_name=self.material.name,
                site_name=self.site.name,
                certificate_id=self.certificate.certificate_id,
                shipping_date="15/01/2026",
            )
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(Action.objects.get(pos_id="ACT-001").shipping_date, date(2026, 1, 15))

    def test_import_keeps_ten_emission_decimals(self):
        response = self._post(
            filled_generic_template(
                material_name=self.material.name,
                site_name=self.site.name,
                certificate_id=self.certificate.certificate_id,
                ei=Decimal("1.2345678912"),
            )
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(Action.objects.get(pos_id="ACT-001").ei, Decimal("1.2345678912"))

    def test_import_truncates_an_emission_past_ten_decimals(self):
        response = self._post(
            filled_generic_template(
                material_name=self.material.name,
                site_name=self.site.name,
                certificate_id=self.certificate.certificate_id,
                ei=Decimal("1.23456789121"),
            )
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(Action.objects.get(pos_id="ACT-001").ei, Decimal("1.2345678912"))

    def test_import_truncates_quantity_to_three_decimals(self):
        response = self._post(
            filled_generic_template(
                material_name=self.material.name,
                site_name=self.site.name,
                certificate_id=self.certificate.certificate_id,
                quantity=Decimal("120000.1234"),
            )
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(Action.objects.get(pos_id="ACT-001").quantity, Decimal("120000.123"))

    def test_import_rejects_quantity_that_truncates_to_zero(self):
        response = self._post(
            filled_generic_template(
                material_name=self.material.name,
                site_name=self.site.name,
                certificate_id=self.certificate.certificate_id,
                quantity=Decimal("0.0004"),
            )
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Action.objects.count(), 0)
        self.assertIn("quantity", response.data["validation_errors"][0]["errors"])

    def test_import_accepts_working_date_as_month_year(self):
        response = self._post(
            filled_generic_template(
                material_name=self.material.name,
                site_name=self.site.name,
                certificate_id=self.certificate.certificate_id,
                working_date="02/2026",
            )
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(Action.objects.get(pos_id="ACT-001").working_date, date(2026, 2, 1))

    def test_import_accepts_blank_shipping_method(self):
        response = self._post(
            filled_generic_template(
                material_name=self.material.name,
                site_name=self.site.name,
                certificate_id=self.certificate.certificate_id,
                shipping_method=None,
            )
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(Action.objects.get(pos_id="ACT-001").shipping_method, "")

    def test_import_rejects_missing_pos_id(self):
        response = self._post(
            filled_generic_template(
                material_name=self.material.name,
                site_name=self.site.name,
                certificate_id=self.certificate.certificate_id,
                pos_id=None,
            )
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Action.objects.count(), 0)
        self.assertEqual(StoredFile.objects.count(), 0)
        self.assertIn("pos_id", response.data["validation_errors"][0]["errors"])

    def test_import_rejects_unknown_material(self):
        response = self._post(
            filled_generic_template(
                material_name="Inconnue",
                site_name=self.site.name,
                certificate_id=self.certificate.certificate_id,
            )
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Action.objects.count(), 0)
        self.assertEqual(StoredFile.objects.count(), 0)
        self.assertTrue(response.data["validation_errors"])

    def test_import_rejects_unknown_certificate(self):
        response = self._post(
            filled_generic_template(
                material_name=self.material.name,
                site_name=self.site.name,
                certificate_id="UNKNOWN-CERT",
            )
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Action.objects.count(), 0)
        self.assertEqual(StoredFile.objects.count(), 0)
        self.assertTrue(response.data["validation_errors"])

    def test_import_deletes_file_when_action_create_fails(self):
        with (
            patch(
                "traceability.services.action_excel_import.Action.bulk_create",
                side_effect=RuntimeError("db down"),
            ),
            patch("django.db.models.fields.files.FieldFile.delete") as mock_delete,
            patch.object(getLogger("django.request"), "error"),
        ):
            with self.assertRaises(RuntimeError):
                self._post(
                    filled_generic_template(
                        material_name=self.material.name,
                        site_name=self.site.name,
                        certificate_id=self.certificate.certificate_id,
                    )
                )

        mock_delete.assert_called_once_with(save=False)
        self.assertEqual(Action.objects.count(), 0)
        self.assertEqual(StoredFile.objects.count(), 0)

    def test_import_accepts_material_with_lhv_only(self):
        material = MaterialFactory(code="H2-ONLY", name="Hydrogène sans densité", lhv=Decimal("120"), density=None)

        response = self._post(
            filled_generic_template(
                material_name=material.name,
                site_name=self.site.name,
                certificate_id=self.certificate.certificate_id,
            )
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(Action.objects.get(pos_id="ACT-001").material, material)

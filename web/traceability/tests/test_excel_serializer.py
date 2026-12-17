from datetime import date
from decimal import Decimal
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock

from django.test import SimpleTestCase
from openpyxl import load_workbook
from rest_framework import serializers

from core.serializer_fields import LabelChoiceField
from traceability.handlers.action import ActionIndustryHandler
from traceability.models import Action
from traceability.serializers.excel import (
    ActionExcelImportSerializer,
    DeliveryYearField,
    EmissionField,
    MaterialField,
    QuantityField,
)
from traceability.services.excel_parser import ExcelParseError
from traceability.services.excel_template import generate_template


class BiomassImportSerializer(ActionExcelImportSerializer):
    material = MaterialField(label="Combustible")
    quantity = QuantityField(label="Quantité livrée (kg)")
    delivery_year = DeliveryYearField()
    eec = EmissionField(label="EEC")
    etd = EmissionField(label="ETD", style={"color": "#FCE4D6"})

    class Meta:
        model = Action
        fields = ["material", "quantity", "delivery_year", "eec", "etd"]

    def validate(self, attrs):
        attrs = super().validate(attrs)
        attrs["working_date"] = date(attrs.pop("delivery_year"), 12, 31)
        return attrs


class ExcelModelSerializerTest(SimpleTestCase):
    def setUp(self):
        self.material = SimpleNamespace(name="Bois")
        self.lookup = Mock(return_value=[self.material])
        self.context = {"handler": SimpleNamespace(lookups=SimpleNamespace(material=self.lookup)), "entity": object()}
        self.serializer = BiomassImportSerializer(context=self.context)

    def get_handler(self, serializer=None):
        handler = ActionIndustryHandler()
        handler.excel_import_serializer_class = type(serializer or self.serializer)
        handler.lookups = self.context["handler"].lookups
        return handler

    def workbook(self, serializer=None):
        serializer = serializer or self.serializer
        return load_workbook(
            generate_template(serializer.excel_fields, getattr(serializer.Meta, "template_title", "Import"))
        )

    def serialize_workbook(self, workbook):
        output = BytesIO()
        workbook.save(output)
        workbook.close()
        output.seek(0)
        return output

    def write_row(self, sheet, row, values):
        for column, value in enumerate(values, 1):
            sheet.cell(row, column, value)

    def test_proposed_api_round_trip(self):
        workbook = self.workbook()
        self.write_row(workbook["Import"], 3, ["Bois", 1200.1239, 2026, 0, 15.339000000000002])
        file = self.serialize_workbook(workbook)
        rows = self.get_handler().parse_import_file(file, **self.context)
        self.assertEqual(rows[0]["material"], "Bois")
        self.assertEqual(rows[0]["delivery_year"], 2026)
        serializer = BiomassImportSerializer(data=rows, many=True, context=self.context)
        serializer.is_valid(raise_exception=True)
        attrs = serializer.validated_data[0]
        self.assertEqual(attrs["material"], self.material)
        self.assertEqual(attrs["working_date"], date(2026, 12, 31))
        self.assertEqual(attrs["quantity"], Decimal("1200.123"))
        self.assertEqual(attrs["etd"], Decimal("15.3390000000"))
        self.assertNotIn("delivery_year", attrs)
        self.lookup.assert_called_with(self.context["entity"])
        self.assertEqual(file.tell(), 0)

    def test_metadata_and_relation_options(self):
        workbook = self.workbook()
        self.addCleanup(workbook.close)
        sheet = workbook["Import"]
        self.assertEqual(
            [cell.value for cell in sheet[1]], ["Combustible", "Quantité livrée (kg)", "Année de livraison", "EEC", "ETD"]
        )
        self.assertEqual(sheet["B2"].value, self.serializer.fields["quantity"].help_text)
        self.assertEqual(sheet["E1"].fill.fgColor.rgb, "FFFCE4D6")
        self.assertEqual(workbook["References"]["A2"].value, "Bois")
        self.assertEqual(workbook["References"].sheet_state, "hidden")

    def test_empty_template_and_parse_do_not_resolve_relations(self):
        file = generate_template(self.serializer.excel_fields, "Import")
        self.lookup.reset_mock()
        self.assertEqual(self.get_handler().parse_import_file(file, **self.context), [])
        self.lookup.assert_not_called()

    def test_invalid_file(self):
        with self.assertRaises(ExcelParseError):
            self.get_handler().parse_import_file(BytesIO(b"invalid"), **self.context)

    def test_invalid_structure(self):
        for kind in ("missing", "duplicate", "unknown", "worksheet", "hints"):
            with self.subTest(kind=kind):
                workbook = self.workbook()
                sheet = workbook["Import"]
                if kind == "missing":
                    sheet.delete_cols(1)
                elif kind == "duplicate":
                    sheet["A1"] = sheet["B1"].value
                elif kind == "unknown":
                    sheet["F1"] = "Autre"
                elif kind == "worksheet":
                    sheet.title = "Autre"
                else:
                    sheet.delete_rows(2)
                with self.assertRaises(ExcelParseError):
                    self.get_handler().parse_import_file(self.serialize_workbook(workbook), **self.context)

    def test_reordered_columns_use_labels(self):
        workbook = self.workbook()
        sheet = workbook["Import"]
        for row in (1, 2):
            sheet.cell(row, 1).value, sheet.cell(row, 2).value = sheet.cell(row, 2).value, sheet.cell(row, 1).value
        self.write_row(sheet, 3, [1200, "Bois", 2026, 0, 0])
        rows = self.get_handler().parse_import_file(self.serialize_workbook(workbook), **self.context)
        self.assertEqual(rows[0]["material"], "Bois")
        self.assertEqual(rows[0]["quantity"], 1200)

    def test_internal_blank_rows_preserve_error_positions(self):
        workbook = self.workbook()
        sheet = workbook["Import"]
        self.write_row(sheet, 3, ["Bois", 1200, 2026, 0, 0])
        self.write_row(sheet, 5, ["Bois", 1200, 2026, 0, 0])
        rows = self.get_handler().parse_import_file(self.serialize_workbook(workbook), **self.context)
        self.assertEqual(len(rows), 3)
        serializer = BiomassImportSerializer(data=rows, many=True, context=self.context)
        self.assertFalse(serializer.is_valid())
        self.assertEqual(list(serializer.errors), [1])

    def test_inheritance_model_fields_and_get_fields(self):
        class CustomImport(BiomassImportSerializer):
            class Meta(BiomassImportSerializer.Meta):
                fields = ["pos_id", "material", "quantity", "created_at"]

            def get_fields(self):
                fields = super().get_fields()
                fields["quantity"].label = "Livraison"
                return fields

        serializer = CustomImport(context=self.context)
        workbook = self.workbook(serializer)
        self.addCleanup(workbook.close)
        self.assertEqual(
            [cell.value for cell in workbook["Import"][1]], [serializer.fields["pos_id"].label, "Combustible", "Livraison"]
        )

    def test_no_hint_row_and_choices(self):
        class ChoiceImport(ActionExcelImportSerializer):
            type = serializers.ChoiceField(choices=[("CONSUME", "Consommation")], label="Type")
            shipping_method = LabelChoiceField(choices=Action.SHIPPING_METHODS, label="Transport")

            class Meta:
                model = Action
                fields = ["type", "shipping_method"]

        serializer = ChoiceImport()
        workbook = self.workbook(serializer)
        self.assertEqual(serializer.data_start_row, 2)
        self.assertEqual(workbook["References"]["A2"].value, "CONSUME")
        self.assertEqual(workbook["References"]["B2"].value, "Transport routier")
        self.write_row(workbook["Import"], 2, ["CONSUME", "Transport routier"])
        rows = self.get_handler(serializer).parse_import_file(self.serialize_workbook(workbook), **self.context)
        result = ChoiceImport(data=rows, many=True)
        result.is_valid(raise_exception=True)
        self.assertEqual(result.validated_data[0]["shipping_method"], Action.ROAD)

    def test_negative_emissions_rejected(self):
        serializer = BiomassImportSerializer(
            data=[{"material": "Bois", "quantity": 1, "delivery_year": 2026, "eec": -1, "etd": 0}],
            many=True,
            context=self.context,
        )
        self.assertFalse(serializer.is_valid())
        self.assertIn("eec", serializer.errors[0])

    def test_dropdowns_past_column_z(self):
        class WideImport(ActionExcelImportSerializer):
            class Meta:
                model = Action
                fields = []

            def get_fields(self):
                return {
                    f"column_{index}": serializers.ChoiceField(choices=["A", "B"], label=f"Column {index}")
                    for index in range(28)
                }

        serializer = WideImport()
        workbook = self.workbook(serializer)
        self.addCleanup(workbook.close)
        validations = list(workbook["Import"].data_validations.dataValidation)
        self.assertEqual(str(validations[-1].sqref), "AB2:AB1000")
        self.assertEqual(validations[-1].formula1, "References!$AB$2:$AB$3")

    def test_duplicate_labels_are_configuration_errors(self):
        class DuplicateImport(BiomassImportSerializer):
            def get_fields(self):
                fields = super().get_fields()
                fields["quantity"].label = fields["material"].label
                return fields

        with self.assertRaisesMessage(ValueError, "unique"):
            generate_template(DuplicateImport(context=self.context).excel_fields, "Import")

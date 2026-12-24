from io import BytesIO
from unittest.mock import Mock

import xlsxwriter
from django.test import SimpleTestCase, TestCase
from openpyxl import load_workbook
from rest_framework import serializers

from core.excel_template import build_serialized_sheet, write_data_sheet
from traceability.services.excel_parser import ExcelParseError, parse_file
from traceability.services.excel_template import generate_template
from traceability.tests.excel import GENERIC_ROW, GenericExcelHandler, fill_action_template


class ReferenceSheetTemplateTest(SimpleTestCase):
    def test_serialized_sheet_can_be_written_to_a_workbook(self):
        class ExportSerializer(serializers.Serializer):
            name = serializers.CharField(label="Nom")
            quantity = serializers.IntegerField(label="Quantité")

        serializer = ExportSerializer([{"name": "Bois", "quantity": 42}], many=True)
        output = BytesIO()
        workbook = xlsxwriter.Workbook(output, {"in_memory": True})
        write_data_sheet(workbook, build_serialized_sheet("Export", serializer), indent=1)
        workbook.close()
        output.seek(0)
        result = load_workbook(output)
        self.addCleanup(result.close)

        self.assertEqual(list(result["Export"].values), [("Nom", "Quantité"), ("Bois", 42)])
        self.assertEqual(result["Export"]["A2"].alignment.indent, 1)

    def test_reference_sheets_have_styled_headers_and_serialized_rows(self):
        class FuelsSerializer(serializers.Serializer):
            name = serializers.CharField(label="Nom", help_text="Nom du combustible")
            category = serializers.CharField(label="Catégorie", allow_null=True)
            waste = serializers.BooleanField(label="Déchet")

            class Meta:
                sheet_title = "Combustibles"
                source = Mock(
                    all=Mock(
                        return_value=[
                            {"name": "Bois", "category": "Forêt", "waste": False},
                            {"name": "=texte", "category": None, "waste": True},
                        ]
                    )
                )

        class SitesSerializer(serializers.Serializer):
            name = serializers.CharField(label="Site")

            class Meta:
                sheet_title = "Sites"
                source = Mock(all=Mock(return_value=[{"name": "Chaufferie"}]))

        with generate_template(
            {"name": serializers.CharField(label="Nom")}, "Actions", [FuelsSerializer, SitesSerializer]
        ) as file_handle:
            workbook = load_workbook(file_handle)
        self.addCleanup(workbook.close)

        self.assertEqual(workbook.sheetnames, ["Actions", "References", "Combustibles", "Sites"])
        self.assertEqual(
            list(workbook["Combustibles"].values),
            [("Nom", "Catégorie", "Déchet"), ("Bois", "Forêt", "Non"), ("=texte", None, "Oui")],
        )
        self.assertEqual(workbook["Combustibles"]["A3"].data_type, "s")
        self.assertEqual(workbook["Sites"]["A1"].value, "Site")
        self.assertEqual(workbook["Sites"]["A2"].value, "Chaufferie")
        self.assertEqual(workbook["Combustibles"]["A1"].alignment.indent, workbook["Actions"]["A1"].alignment.indent)
        self.assertTrue(workbook["Combustibles"]["A1"].font.bold)
        self.assertEqual(workbook["Combustibles"]["A2"].alignment.indent, 1)


class ActionExcelTemplateTest(TestCase):
    def test_template_cells_have_text_indent(self):
        fields = {
            "name": serializers.CharField(label="Nom", help_text="Indication"),
            "type": serializers.ChoiceField(label="Type", choices=["A", "B"]),
        }
        with generate_template(fields, "Actions") as file_handle:
            workbook = load_workbook(filename=file_handle)
        self.addCleanup(workbook.close)
        sheet = workbook["Actions"]

        self.assertEqual(sheet["A1"].alignment.indent, 1)
        self.assertEqual(sheet["A2"].alignment.indent, 1)
        self.assertEqual(sheet.column_dimensions["A"].alignment.indent, 1)
        self.assertEqual(sheet["B3"].alignment.indent, 1)
        self.assertEqual(sheet.row_dimensions[1].height, 30)
        self.assertEqual(sheet.row_dimensions[2].height, 60)
        self.assertTrue(sheet["A1"].alignment.wrap_text)
        self.assertTrue(sheet["A2"].alignment.wrap_text)
        self.assertTrue(sheet.column_dimensions["A"].alignment.wrap_text)
        self.assertTrue(sheet["B3"].alignment.wrap_text)
        self.assertEqual(sheet["A1"].alignment.vertical, "center")
        self.assertEqual(sheet["A2"].alignment.vertical, "center")
        self.assertEqual(sheet.column_dimensions["A"].alignment.vertical, "center")
        self.assertEqual(sheet["B3"].alignment.vertical, "center")

    def test_template_headers_match_handler_columns(self):
        handler = GenericExcelHandler()
        serializer = handler.excel_import_serializer_class(context={"handler": handler})
        file_handle = generate_template(serializer.excel_fields, serializer.template_title)
        workbook = load_workbook(filename=file_handle)
        file_handle.close()
        self.addCleanup(workbook.close)

        headers = [cell.value for cell in workbook["Actions"][1]]
        self.assertEqual(headers, [field.label for field in handler.excel_import_serializer_class().excel_fields.values()])


class ParseActionImportFileTest(TestCase):
    def test_rejects_unknown_columns(self):
        handler = GenericExcelHandler()
        buffer = fill_action_template(
            handler,
            GENERIC_ROW,
            extra_headers=[("Colonne inconnue", "valeur ignorée")],
        )

        serializer = handler.excel_import_serializer_class(context={"handler": handler})
        with self.assertRaises(ExcelParseError):
            parse_file(buffer, serializer.excel_fields, serializer.template_title)

    def test_maps_headers_to_keys(self):
        handler = GenericExcelHandler()
        serializer = handler.excel_import_serializer_class(context={"handler": handler})
        rows = parse_file(fill_action_template(handler, GENERIC_ROW), serializer.excel_fields, serializer.template_title)

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["pos_id"], "ACT-001")
        self.assertEqual(rows[0]["material"], "Matière")
        self.assertEqual(rows[0]["etd"], 0)
        self.assertNotIn("Colonne inconnue", rows[0])

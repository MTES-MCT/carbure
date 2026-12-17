from django.test import TestCase
from openpyxl import load_workbook

from traceability.services.excel_parser import ExcelParseError, parse_file
from traceability.services.excel_template import generate_template
from traceability.tests.excel import GENERIC_ROW, GenericExcelHandler, fill_action_template


class ActionExcelTemplateTest(TestCase):
    def test_template_headers_match_handler_columns(self):
        handler = GenericExcelHandler()
        serializer = handler.excel_import_serializer_class(context={"handler": handler})
        file_handle = generate_template(serializer.excel_fields, serializer.Meta.template_title)
        workbook = load_workbook(filename=file_handle)
        file_handle.close()
        self.addCleanup(workbook.close)

        headers = [cell.value for cell in workbook["Import actions H2"][1]]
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
            parse_file(buffer, serializer.excel_fields, serializer.Meta.template_title)

    def test_maps_headers_to_keys(self):
        handler = GenericExcelHandler()
        serializer = handler.excel_import_serializer_class(context={"handler": handler})
        rows = parse_file(
            fill_action_template(handler, GENERIC_ROW), serializer.excel_fields, serializer.Meta.template_title
        )

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["pos_id"], "ACT-001")
        self.assertEqual(rows[0]["material"], "Matière")
        self.assertEqual(rows[0]["etd"], 0)
        self.assertNotIn("Colonne inconnue", rows[0])

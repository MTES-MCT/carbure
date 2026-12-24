import os

from django.test import SimpleTestCase
from openpyxl import load_workbook
from rest_framework import serializers

from core.excel_template import (
    DATA_START_ROW,
    DATA_START_ROW_WITH_COMMENTS,
    HEADER_ROW,
    LAST_DATA_ROW,
    build_serialized_sheet,
    build_template_columns,
    create_import_template,
    to_snake_case,
)


class ImportExportTemplateTests(SimpleTestCase):
    def _load_workbook(self, title, columns):
        file_handle = create_import_template(title=title, columns=columns)
        self.addCleanup(self._cleanup_template, file_handle.name)
        file_handle.close()
        return load_workbook(file_handle.name)

    @staticmethod
    def _cleanup_template(path):
        if os.path.exists(path):
            os.remove(path)

    def test_create_import_template_builds_sheets_headers_and_validations(self):
        columns = [
            {"header": "Name"},
            {"header": "Status", "options": ["Active", "Inactive"]},
            {"header": "Type", "options": ["A", "B", "C"]},
        ]

        workbook = self._load_workbook("My Template", columns)
        self.addCleanup(workbook.close)

        main_sheet = workbook["My Template"]
        reference_sheet = workbook["References"]

        self.assertEqual([cell.value for cell in main_sheet[HEADER_ROW]], ["Name", "Status", "Type"])
        self.assertEqual(reference_sheet.sheet_state, "hidden")
        self.assertTrue(reference_sheet.protection.sheet)
        self.assertEqual([cell.value for cell in reference_sheet[1]], ["Name", "Status", "Type"])
        self.assertEqual(reference_sheet["B2"].value, "Active")
        self.assertEqual(reference_sheet["B3"].value, "Inactive")
        self.assertEqual(reference_sheet["C2"].value, "A")
        self.assertEqual(reference_sheet["C4"].value, "C")

        validations = main_sheet.data_validations.dataValidation
        self.assertEqual(len(validations), 2)

        def normalize_formula(formula):
            if formula and not formula.startswith("="):
                return f"={formula}"
            return formula

        validation_data = {(normalize_formula(dv.formula1), str(dv.sqref)) for dv in validations}
        self.assertEqual(
            validation_data,
            {
                ("=References!$B$2:$B$3", f"B{DATA_START_ROW}:B{LAST_DATA_ROW}"),
                ("=References!$C$2:$C$4", f"C{DATA_START_ROW}:C{LAST_DATA_ROW}"),
            },
        )

    def test_create_import_template_writes_comment_row_and_shifts_validation(self):
        columns = [
            {"header": "Name", "comment": "obligatoire"},
            {"header": "Status", "options": ["Active", "Inactive"]},
        ]

        workbook = self._load_workbook("With Comments", columns)
        self.addCleanup(workbook.close)
        main_sheet = workbook["With Comments"]

        self.assertEqual([cell.value for cell in main_sheet[HEADER_ROW]], ["Name", "Status"])
        self.assertEqual([cell.value for cell in main_sheet[DATA_START_ROW]], ["obligatoire", None])
        self.assertEqual(main_sheet.row_dimensions[HEADER_ROW].height, 30)
        self.assertEqual(main_sheet.row_dimensions[DATA_START_ROW].height, 60)
        for row in (HEADER_ROW, DATA_START_ROW):
            self.assertTrue(main_sheet.cell(row, 1).alignment.wrap_text)
        self.assertTrue(main_sheet.column_dimensions["A"].alignment.wrap_text)
        self.assertTrue(main_sheet[f"B{DATA_START_ROW_WITH_COMMENTS}"].alignment.wrap_text)

        validations = main_sheet.data_validations.dataValidation
        self.assertEqual(len(validations), 1)
        self.assertEqual(str(validations[0].sqref), f"B{DATA_START_ROW_WITH_COMMENTS}:B{LAST_DATA_ROW}")

    def test_create_import_template_skips_validation_when_no_options(self):
        columns = [{"header": "Name"}]
        workbook = self._load_workbook("Only Name", columns)
        self.addCleanup(workbook.close)

        main_sheet = workbook["Only Name"]
        self.assertEqual(len(main_sheet.data_validations.dataValidation), 0)

    def test_serializer_column_widths_apply_to_import_and_data_sheets(self):
        class RowSerializer(serializers.Serializer):
            name = serializers.CharField(style={"width": 20})
            status = serializers.CharField()

        serializer = RowSerializer([{"name": "Example", "status": "Active"}], many=True)
        columns = build_template_columns(serializer.child.fields)
        reference = build_serialized_sheet("Data", serializer)
        file_handle = create_import_template("Import", columns, reference_sheets=[reference])
        self.addCleanup(self._cleanup_template, file_handle.name)
        file_handle.close()
        workbook = load_workbook(file_handle.name)
        self.addCleanup(workbook.close)

        for sheet_name in ("Import", "Data"):
            with self.subTest(sheet=sheet_name):
                dimensions = workbook[sheet_name].column_dimensions
                # XlsxWriter adds Excel's column-width padding to the stored value.
                self.assertAlmostEqual(dimensions["A"].width, 20.7109375)
                self.assertAlmostEqual(dimensions["B"].width, 35.7109375)

        self.assertEqual(workbook["Data"].row_dimensions[1].height, 30)
        self.assertIsNone(workbook["Data"].row_dimensions[2].height)
        self.assertTrue(workbook["Data"]["A1"].alignment.wrap_text)
        self.assertTrue(workbook["Data"]["A2"].alignment.wrap_text)

    def test_create_import_template_uses_snake_case_filename(self):
        file_handle = create_import_template("My Fancy-Title!", columns=[])
        self.addCleanup(self._cleanup_template, file_handle.name)
        file_handle.close()

        self.assertRegex(os.path.basename(file_handle.name), r"^my_fancy_title_import_template_[0-9a-f-]{36}\.xlsx$")

    def test_templates_with_the_same_title_use_separate_files(self):
        with (
            create_import_template("Import", [{"header": "First"}]) as first,
            create_import_template("Import", [{"header": "Second"}]) as second,
        ):
            self.addCleanup(self._cleanup_template, first.name)
            self.addCleanup(self._cleanup_template, second.name)
            self.assertNotEqual(first.name, second.name)
            for file_handle, expected_header in ((first, "First"), (second, "Second")):
                workbook = load_workbook(file_handle)
                self.addCleanup(workbook.close)
                self.assertEqual(workbook["Import"]["A1"].value, expected_header)

    def test_to_snake_case_handles_punctuation_and_camel_case(self):
        self.assertEqual(to_snake_case("My Fancy-Title!"), "my_fancy_title")
        self.assertEqual(to_snake_case("HelloWorld"), "hello_world")

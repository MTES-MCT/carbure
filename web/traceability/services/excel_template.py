"""Render traceability import templates from serializer field metadata."""

from io import BytesIO

import xlsxwriter
from django.utils.encoding import force_str
from rest_framework import serializers
from xlsxwriter.utility import xl_col_to_name

from core.serializer_fields import LabelChoiceField

LAST_DATA_ROW = 1000


def build_template_columns(fields):
    columns = []
    headers = set()
    for name, field in fields.items():
        header = force_str(field.label or name)
        if header in headers:
            raise ValueError("Excel field labels must be unique.")
        headers.add(header)
        columns.append({"header": header, "comment": force_str(field.help_text or ""), "color": field.style.get("color")})
    return columns


def get_field_options(field):
    if isinstance(field, LabelChoiceField):
        return [force_str(label) for label in field.choices.values()]
    if isinstance(field, serializers.ChoiceField):
        return [force_str(value) for value in field.choices]
    if isinstance(field, serializers.SlugRelatedField):
        return [getattr(instance, field.slug_field) for instance in field.get_queryset()]
    return []


def generate_template(fields, title):
    columns = build_template_columns(fields)
    for column, field in zip(columns, fields.values()):
        column["options"] = get_field_options(field)
    return create_template(title, columns)


def get_data_start_row(columns):
    return 3 if any(column["comment"] for column in columns) else 2


def create_template(title, columns):
    output = BytesIO()
    with xlsxwriter.Workbook(output) as workbook:
        sheet = workbook.add_worksheet(title)
        references = workbook.add_worksheet("References")
        references.hide()
        references.protect()

        first_data_row = get_data_start_row(columns)
        sheet.set_row(0, 24)
        if first_data_row == 3:
            sheet.set_row(1, 36)

        for index, column in enumerate(columns):
            formats = create_column_formats(workbook, column["color"])
            write_column(sheet, index, column, formats, first_data_row)
            write_dropdown(sheet, references, index, column, formats["data"], first_data_row)

    output.seek(0)
    return output


def create_column_formats(workbook, color):
    # Filled dropdown cells lose gridlines in Excel and column styles in Numbers.
    # Give every section a visible border, including its data cells.
    common = {"border": 1, "border_color": "#B4B4B4"}
    if color:
        common["bg_color"] = color
    return {
        "header": workbook.add_format({**common, "bold": True, "text_wrap": True, "valign": "vcenter"}),
        "hint": workbook.add_format({**common, "italic": True, "font_color": "#000000", "text_wrap": True}),
        "data": workbook.add_format(common),
    }


def write_column(sheet, index, column, formats, first_data_row):
    sheet.write(0, index, column["header"], formats["header"])
    sheet.set_column(index, index, 35, formats["data"])
    if first_data_row == 3:
        sheet.write(1, index, column["comment"], formats["hint"])


def write_dropdown(sheet, references, index, column, data_format, first_data_row):
    options = column.get("options", [])
    references.write(0, index, column["header"])
    for row, value in enumerate(options, start=1):
        references.write(row, index, value)
    if not options:
        return

    letter = xl_col_to_name(index)
    sheet.data_validation(
        f"{letter}{first_data_row}:{letter}{LAST_DATA_ROW}",
        {"validate": "list", "source": f"=References!${letter}$2:${letter}${len(options) + 1}"},
    )
    # Numbers ignores column styles on validated cells, so format each cell.
    for row in range(first_data_row - 1, LAST_DATA_ROW):
        sheet.write_blank(row, index, None, data_format)

import re
from typing import NotRequired, TypedDict
from uuid import uuid4

import xlsxwriter
from django.utils.encoding import force_str
from xlsxwriter.utility import xl_col_to_name

HEADER_ROW = 1
DATA_START_ROW = 2
DATA_START_ROW_WITH_COMMENTS = 3
FONT_SIZE = 14


class TemplateColumns(TypedDict):
    header: str
    options: NotRequired[list]
    comment: NotRequired[str]
    background: NotRequired[str]
    width: NotRequired[float]


class ExcelSheet(TypedDict):
    title: str
    columns: list[TemplateColumns]
    rows: list[list]


def build_template_columns(fields):
    columns = []
    headers = set()
    for name, field in fields.items():
        header = force_str(field.label or name)
        if header in headers:
            raise ValueError("Excel field labels must be unique.")
        headers.add(header)
        columns.append(
            {
                "header": header,
                "comment": force_str(field.help_text or ""),
                "background": field.style.get("background"),
                "width": field.style.get("width", 35),
            }
        )
    return columns


def build_serialized_sheet(title, serializer):
    fields = serializer.child.fields
    columns = build_template_columns(fields)
    for column in columns:
        column["comment"] = ""
    return {
        "title": title,
        "columns": columns,
        "rows": [[row.get(name) for name in fields] for row in serializer.data],
    }


def get_data_start_row(columns: list[TemplateColumns]) -> int:
    if any(spec.get("comment") for spec in columns):
        return DATA_START_ROW_WITH_COMMENTS
    return DATA_START_ROW


def _cell_format(workbook, background=None, **props):
    props.setdefault("border", 1)
    props.setdefault("border_color", "#B4B4B4")
    props.setdefault("font_size", FONT_SIZE)
    if background:
        props["bg_color"] = background
    return workbook.add_format(props)


def _formats_for_column(workbook, background=None, indent=0, valign=None):
    alignment = {"valign": valign} if valign else {}
    return {
        "header": _cell_format(workbook, background, bold=True, text_wrap=True, valign="vcenter", indent=indent),
        "comment": _cell_format(
            workbook, background, italic=True, font_color="#000000", text_wrap=True, indent=indent, **alignment
        ),
        "column": _cell_format(workbook, background, text_wrap=True, indent=indent, **alignment),
    }


def prepare_sheet(workbook, sheet, columns, indent=0, valign=None):
    first_data_row = get_data_start_row(columns)
    has_comments = first_data_row == DATA_START_ROW_WITH_COMMENTS
    sheet.set_row(HEADER_ROW - 1, 30)
    if has_comments:
        sheet.set_row(DATA_START_ROW - 1, 60)
    formats = []
    for col, spec in enumerate(columns):
        column_formats = _formats_for_column(workbook, spec.get("background"), indent=indent, valign=valign)
        sheet.write(HEADER_ROW - 1, col, spec["header"], column_formats["header"])
        sheet.set_column(col, col, spec.get("width", 35), column_formats["column"])
        if has_comments:
            sheet.write(DATA_START_ROW - 1, col, spec.get("comment", ""), column_formats["comment"])
        formats.append(column_formats)
    return first_data_row, formats


def write_data_sheet(workbook, definition: ExcelSheet, indent=0, valign=None):
    sheet = workbook.add_worksheet(definition["title"])
    data_row, formats = prepare_sheet(workbook, sheet, definition["columns"], indent, valign)
    for row_index, row in enumerate(definition["rows"], start=data_row - 1):
        for col, value in enumerate(row):
            cell_format = formats[col]["column"]
            if isinstance(value, bool):
                value = "Oui" if value else "Non"
            if isinstance(value, str):
                sheet.write_string(row_index, col, value, cell_format)
            else:
                sheet.write(row_index, col, value, cell_format)
    return sheet


LAST_DATA_ROW = 1000


def _add_dropdown(main_sheet, reference_sheet, col, spec, first_data_row, data_format):
    """List options live on the hidden References sheet and feed the column dropdown."""
    options = spec.get("options") or []
    reference_sheet.write(0, col, spec["header"])
    for row, value in enumerate(options, start=1):
        reference_sheet.write(row, col, value)

    if not options:
        return

    column_letter = xl_col_to_name(col)
    main_sheet.data_validation(
        f"{column_letter}{first_data_row}:{column_letter}{LAST_DATA_ROW}",
        {
            "validate": "list",
            "source": f"=References!${column_letter}$2:${column_letter}${len(options) + 1}",
        },
    )
    # Numbers ignores column styles on validated cells; stamp fill/border on the cells.
    if data_format:
        for row in range(first_data_row - 1, LAST_DATA_ROW):
            main_sheet.write_blank(row, col, None, data_format)


def create_import_template(
    title: str,
    columns: list[TemplateColumns],
    indent: int = 0,
    valign: str | None = None,
    reference_sheets: list[ExcelSheet] | None = None,
):
    path = f"/tmp/{to_snake_case(title)}_import_template_{uuid4()}.xlsx"
    workbook = xlsxwriter.Workbook(path)
    workbook.formats[0].set_font_size(FONT_SIZE)
    main_sheet = workbook.add_worksheet(title)
    reference_sheet = workbook.add_worksheet("References")
    reference_sheet.hide()
    reference_sheet.protect()

    first_data_row, formats = prepare_sheet(workbook, main_sheet, columns, indent, valign)
    for col, spec in enumerate(columns):
        _add_dropdown(main_sheet, reference_sheet, col, spec, first_data_row, formats[col]["column"])

    for reference in reference_sheets or []:
        write_data_sheet(workbook, reference, indent, valign)

    workbook.close()
    return open(path, "rb")


def to_snake_case(value: str) -> str:
    value = re.sub(r"[^\w\s]", "", value)
    value = re.sub(r"[\s\-]+", "_", value)
    value = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", value)
    value = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", value)
    value = re.sub(r"_+", "_", value)
    return value.strip("_").lower()

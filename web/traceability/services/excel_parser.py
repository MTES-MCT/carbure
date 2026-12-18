"""Read and validate the structure of traceability Excel imports."""

from openpyxl import load_workbook

from core.import_export_template import DATA_START_ROW_WITH_COMMENTS, get_data_start_row
from traceability.services.excel_template import build_template_columns


class ExcelParseError(ValueError):
    """The workbook cannot be read or does not match the import definition."""


class ExcelEmptyFileError(ExcelParseError):
    """The workbook contains no data rows."""


def parse_file(file, fields, title):
    columns = build_template_columns(fields)
    records = iter(read_worksheet(file, title))
    headers = next(records, ())
    field_names = resolve_headers(headers, columns, fields)
    if get_data_start_row(columns) == DATA_START_ROW_WITH_COMMENTS:
        validate_hint_row(next(records, ()), headers, columns)
    rows = [dict(zip(field_names, values)) for values in records]
    return trim_empty_trailing_rows(rows)


def open_workbook(file):
    try:
        file.seek(0)
        return load_workbook(file, read_only=True, data_only=True)
    except Exception as exc:
        raise ExcelParseError("Unable to read Excel workbook.") from exc


def read_worksheet(file, title):
    workbook = open_workbook(file)
    try:
        return read_workbook_sheet(workbook, title)
    finally:
        workbook.close()
        file.seek(0)


def read_workbook_sheet(workbook, title):
    if title not in workbook.sheetnames:
        raise ExcelParseError(f"Missing worksheet: {title}.")
    try:
        return list(workbook[title].iter_rows(values_only=True))
    except Exception as exc:
        raise ExcelParseError("Unable to read Excel worksheet.") from exc


def resolve_headers(headers, columns, fields):
    header_to_name = {column["header"]: name for column, name in zip(columns, fields)}
    if len(headers) != len(header_to_name) or set(headers) != set(header_to_name):
        raise ExcelParseError("Missing, duplicate or unknown Excel headers.")
    return [header_to_name[header] for header in headers]


def validate_hint_row(hints, headers, columns):
    hints_by_header = {column["header"]: column["comment"] or None for column in columns}
    expected = tuple(hints_by_header[header] for header in headers)
    if tuple(hints) != expected:
        raise ExcelParseError("Missing or modified Excel hint row.")


def trim_empty_trailing_rows(rows):
    # Styled dropdown cells extend to row 1000. Keep internal blank rows so
    # validation errors retain their actual Excel row numbers.
    while rows and all(value is None for value in rows[-1].values()):
        rows.pop()
    if not rows:
        raise ExcelEmptyFileError("The workbook contains no data rows.")
    return rows

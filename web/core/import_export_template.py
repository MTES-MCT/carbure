import re
from typing import NotRequired, TypedDict
from uuid import uuid4

import xlsxwriter
from django.core.exceptions import PermissionDenied
from django.db.models import QuerySet
from django.urls import path, reverse
from import_export.admin import ImportExportModelAdmin
from xlsxwriter.utility import xl_col_to_name

from core.excel import ExcelResponse

HEADER_ROW = 1
DATA_START_ROW = 2
DATA_START_ROW_WITH_COMMENTS = 3
LAST_DATA_ROW = 1000


class TemplateColumns(TypedDict):
    header: str
    options: NotRequired[list]
    comment: NotRequired[str]
    background: NotRequired[str]


class ImportExportWithTemplateModelAdmin(ImportExportModelAdmin):
    """
    Generate an admin page with django-import-export and the ability to generate a template file.

    Usage:

    @admin.register(MyModel)
    class MyModelAdmin(ImportExportWithTemplateModelAdmin):
        import_template_columns=[
            {
                "header": "my_other_model",
                "options": MyOtherModel.objects.order_by("name").values_list("name", flat=True),
            },
            {
                "header": "my_string_value",
                "options": ["One", "Two"],
            },
        ]
    )
    """

    import_template_name = "admin/import_export/import_with_template_download.html"
    import_template_columns: list[TemplateColumns] = None
    import_template_title = None

    def get_import_context_data(self, **kwargs):
        context = super().get_import_context_data(**kwargs)
        context["import_template_download_url"] = self.get_import_template_download_url()
        return context

    def get_import_template_title(self):
        if self.import_template_title:
            return self.import_template_title
        return self.model._meta.verbose_name

    def get_import_template_columns(self):
        columns = self.import_template_columns or []
        resolved_columns = []
        for spec in columns:
            options = spec.get("options", [])
            if isinstance(options, QuerySet):
                options = options.all()
            resolved_columns.append({**spec, "options": options})
        return resolved_columns

    def get_import_template_url_name(self):
        app_label, model_name = self.get_model_info()
        return f"{app_label}_{model_name}_import_template"

    def get_import_template_download_url(self):
        if not self.get_import_template_columns():
            return None
        return reverse(
            f"admin:{self.get_import_template_url_name()}",
            current_app=self.admin_site.name,
        )

    def get_urls(self):
        urls = super().get_urls()
        if not self.get_import_template_columns():
            return urls
        return [
            path(
                "import-template/",
                self.admin_site.admin_view(self.import_template_view),
                name=self.get_import_template_url_name(),
            ),
            *urls,
        ]

    def import_template_view(self, request):
        if not self.has_import_permission(request):
            raise PermissionDenied
        return ExcelResponse(
            create_import_template(
                title=self.get_import_template_title(),
                columns=self.get_import_template_columns(),
            )
        )


def get_data_start_row(columns: list[TemplateColumns]) -> int:
    if any(spec.get("comment") for spec in columns):
        return DATA_START_ROW_WITH_COMMENTS
    return DATA_START_ROW


def _cell_format(workbook, background=None, **props):
    # Excel hides gridlines on filled cells; Numbers also drops column styles on
    # dropdown cells. A thin border on the format keeps the grid visible.
    props.setdefault("border", 1)
    props.setdefault("border_color", "#B4B4B4")
    if background:
        props["bg_color"] = background
    return workbook.add_format(props)


def _formats_for_column(workbook, background=None, indent=0, valign=None):
    """Header, hint row and data cells of a column share the same background."""
    alignment = {"valign": valign} if valign else {}
    return {
        "header": _cell_format(workbook, background, bold=True, text_wrap=True, valign="vcenter", indent=indent),
        "comment": _cell_format(
            workbook, background, italic=True, font_color="#000000", text_wrap=True, indent=indent, **alignment
        ),
        "column": _cell_format(workbook, background, indent=indent, **alignment),
    }


def _write_column(sheet, col, spec, formats, has_comments):
    sheet.write(HEADER_ROW - 1, col, spec["header"], formats["header"])
    sheet.set_column(col, col, 35, formats["column"])
    if has_comments:
        sheet.write(DATA_START_ROW - 1, col, spec.get("comment", ""), formats["comment"])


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
    title: str, columns: list[TemplateColumns], indent: int = 0, data_row_height: int = 15, valign: str | None = None
):
    path = f"/tmp/{to_snake_case(title)}_import_template_{uuid4()}.xlsx"
    workbook = xlsxwriter.Workbook(path)
    main_sheet = workbook.add_worksheet(title)
    main_sheet.set_default_row(data_row_height)
    reference_sheet = workbook.add_worksheet("References")
    reference_sheet.hide()
    reference_sheet.protect()

    first_data_row = get_data_start_row(columns)
    has_comments = first_data_row == DATA_START_ROW_WITH_COMMENTS
    main_sheet.set_row(HEADER_ROW - 1, 30)
    if has_comments:
        main_sheet.set_row(DATA_START_ROW - 1, 60)

    for col, spec in enumerate(columns):
        formats = _formats_for_column(workbook, spec.get("background"), indent=indent, valign=valign)
        _write_column(main_sheet, col, spec, formats, has_comments)
        _add_dropdown(main_sheet, reference_sheet, col, spec, first_data_row, formats["column"])

    workbook.close()
    return open(path, "rb")


def to_snake_case(value: str) -> str:
    value = re.sub(r"[^\w\s]", "", value)
    value = re.sub(r"[\s\-]+", "_", value)
    value = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", value)
    value = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", value)
    value = re.sub(r"_+", "_", value)
    return value.strip("_").lower()

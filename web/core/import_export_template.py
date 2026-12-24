from django.core.exceptions import PermissionDenied
from django.db.models import QuerySet
from django.urls import path, reverse
from import_export.admin import ImportExportModelAdmin

from core.excel import ExcelResponse
from core.excel_template import TemplateColumns, create_import_template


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

from contextlib import closing

from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework.decorators import action
from rest_framework.exceptions import MethodNotAllowed

from traceability.services.excel_template import generate_template


class ExcelTemplateActionMixin:
    @extend_schema(
        operation_id="download_actions_import_template",
        description="Download the action import Excel template for the given industry.",
        responses={
            200: OpenApiResponse(
                response=OpenApiTypes.BINARY,
                description="Generated Excel file",
            )
        },
    )
    @action(detail=False, methods=["get"], url_path="import/template")
    def download_import_template(self, request, *args, **kwargs):
        if request.handler.excel_import_serializer_class is None:
            raise MethodNotAllowed(request.method)

        serializer = request.handler.excel_import_serializer_class(context=self.get_serializer_context())
        title = getattr(serializer.Meta, "template_title", "Import")

        with closing(generate_template(serializer.excel_fields, title)) as template:
            response = HttpResponse(template.read(), content_type="application/vnd.ms-excel")

        filename = f"carbure_{request.handler.industry.lower()}_template.xlsx"
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response

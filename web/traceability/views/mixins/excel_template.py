from contextlib import closing

from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework.decorators import action
from rest_framework.exceptions import MethodNotAllowed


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

        with closing(request.handler.generate_import_template(**self.get_serializer_context())) as template:
            response = HttpResponse(template.read(), content_type="application/vnd.ms-excel")
        filename = f"import_actions_{request.handler.industry.lower()}_import_template.xlsx"
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response

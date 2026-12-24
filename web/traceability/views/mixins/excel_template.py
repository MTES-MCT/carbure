from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework.decorators import action
from rest_framework.exceptions import MethodNotAllowed

from core.excel import ExcelResponse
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

        return ExcelResponse(
            generate_template(
                serializer.excel_fields,
                serializer.template_title,
                reference_sheets=serializer.Meta.reference_sheets,
                context=serializer.context,
            )
        )

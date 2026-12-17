from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import MethodNotAllowed, ValidationError
from rest_framework.response import Response

from traceability.services.excel_parser import ExcelEmptyFileError, ExcelParseError, parse_file


class ActionExcelUploadSerializer(serializers.Serializer):
    file = serializers.FileField()


class ExcelImportActionMixinErrors:
    INVALID_FILE = "INVALID_FILE"
    EMPTY_FILE = "EMPTY_FILE"


class ExcelImportActionMixin:
    @extend_schema(
        operation_id="import_actions_from_excel",
        description="Create actions from an Excel import template.",
        request=ActionExcelUploadSerializer,
        responses={201: {"type": "object"}, 400: {"type": "object"}},
    )
    @action(detail=False, methods=["post"], url_path="import")
    def import_actions(self, request, *args, **kwargs):
        serializer_class = request.handler.excel_import_serializer_class
        if serializer_class is None:
            raise MethodNotAllowed(request.method)

        file_serializer = ActionExcelUploadSerializer(data=request.data)
        file_serializer.is_valid(raise_exception=True)

        file = file_serializer.validated_data["file"]
        context = {**self.get_serializer_context(), "import_file": file}
        definition = serializer_class(context=context)

        try:
            rows = parse_file(file, definition.excel_fields, definition.template_title)
        except ExcelEmptyFileError:
            return Response({"error": ExcelImportActionMixinErrors.EMPTY_FILE}, status=status.HTTP_400_BAD_REQUEST)
        except ExcelParseError:
            return Response({"error": ExcelImportActionMixinErrors.INVALID_FILE}, status=status.HTTP_400_BAD_REQUEST)

        serializer = serializer_class(data=rows, many=True, context=context)

        try:
            serializer.is_valid(raise_exception=True)
        except ValidationError as exc:
            validation_errors = [
                {"row": definition.data_start_row + index, "errors": error}  #
                for index, error in exc.detail.items()
            ]

            data = {
                "validation_errors": validation_errors,
                "total_errors": len(validation_errors),
                "total_rows_processed": len(rows),
            }

            return Response(data, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            serializer.save()

        return Response({"rows_imported": len(rows)}, status=status.HTTP_201_CREATED)

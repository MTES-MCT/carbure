from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, OpenApiTypes, extend_schema
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from core.excel import ExcelResponse
from core.excel_importer import ExcelValidationError
from saf.serializers.saf_excel_import import (
    SafTicketExcelImportErrorSerializer,
    SafTicketExcelImportRequestSerializer,
    SafTicketExcelImportResponseSerializer,
)
from saf.services.ticket_excel_import import SafTicketExcelImportService
from saf.services.ticket_excel_template import create_saf_ticket_import_template


class ImportYearSerializer(serializers.Serializer):
    year = serializers.IntegerField(min_value=1000, max_value=9999)


YEAR_PARAMETER = OpenApiParameter("year", OpenApiTypes.INT, OpenApiParameter.QUERY, required=True)


class ExcelImportActionMixin:
    @extend_schema(
        parameters=[YEAR_PARAMETER],
        responses={
            (200, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"): OpenApiResponse(
                response=OpenApiTypes.BINARY, description="Modèle XLSX"
            )
        },
    )
    @action(detail=False, methods=["get"], url_path="import/template")
    def download_import_template(self, request, *args, **kwargs):
        query = ImportYearSerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        file = create_saf_ticket_import_template(request.entity, query.validated_data["year"])
        response = ExcelResponse(file)
        response["Content-Type"] = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        response["Content-Disposition"] = 'attachment; filename="saf_ticket_import.xlsx"'
        return response

    @extend_schema(
        parameters=[YEAR_PARAMETER],
        request=SafTicketExcelImportRequestSerializer,
        responses={
            200: SafTicketExcelImportResponseSerializer,
            400: OpenApiResponse(
                response=SafTicketExcelImportErrorSerializer,
                description="Erreurs de lignes ; les erreurs de requête ou de fichier utilisent les champs DRF.",
            ),
        },
    )
    @action(
        detail=False,
        methods=["post"],
        url_path="import",
        parser_classes=[MultiPartParser, FormParser],
        serializer_class=SafTicketExcelImportRequestSerializer,
    )
    def import_tickets_from_excel(self, request, *args, **kwargs):
        query = ImportYearSerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        file_serializer = SafTicketExcelImportRequestSerializer(data=request.data)
        file_serializer.is_valid(raise_exception=True)
        try:
            result = SafTicketExcelImportService.execute(
                file_serializer.validated_data["file"],
                file_serializer.validated_data["mode"],
                request.entity,
                query.validated_data["year"],
            )
        except ExcelValidationError as exc:
            return Response(
                {
                    "validation_errors": exc.validation_errors,
                    "total_errors": len(exc.validation_errors),
                    "total_rows_processed": exc.total_rows_processed,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(result, status=status.HTTP_200_OK)

from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response

from tiruert.models import ElecOperation


class RejectActionMixinErrors:
    OPERATION_NOT_FOUND = "OPERATION_NOT_FOUND"


class RejectActionMixin:
    @extend_schema(
        operation_id="reject_elec_operation",
        description="Set status operation to REJECTED",
        request=None,
        responses={
            status.HTTP_200_OK: OpenApiResponse(response={"status": "rejected"}, description="Success message"),
            status.HTTP_403_FORBIDDEN: OpenApiResponse(description="Only the credited entity can reject a pending cession."),
            status.HTTP_404_NOT_FOUND: OpenApiResponse(
                response={"error": RejectActionMixinErrors.OPERATION_NOT_FOUND}, description="Error message"
            ),
        },
    )
    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        operation = self.get_object()
        if (
            operation.type != ElecOperation.CESSION
            or operation.status != ElecOperation.PENDING
            or operation.credited_entity_id != request.entity.id
        ):
            return Response(status=status.HTTP_403_FORBIDDEN)

        updated = ElecOperation.objects.filter(
            pk=operation.pk, status=ElecOperation.PENDING, type=ElecOperation.CESSION, credited_entity=request.entity
        ).update(status=ElecOperation.REJECTED)
        if not updated:
            return Response(status=status.HTTP_403_FORBIDDEN)

        return Response({"status": "rejected"}, status=status.HTTP_200_OK)

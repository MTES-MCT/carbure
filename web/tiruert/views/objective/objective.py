from datetime import datetime, time

from django.http import Http404
from django.utils.timezone import make_aware
from django_filters.utils import translate_validation
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet

from core.models import Entity
from tiruert.filters import MacFilter, ObjectiveFilter, OperationFilterForBalance
from tiruert.filters.elec_operation import ElecOperationFilterForBalance
from tiruert.models import MacFossilFuel, Objective, ObjectiveSnapshot, Operation
from tiruert.models.elec_operation import ElecOperation
from tiruert.permissions import HasTiruertRightsObjectives
from tiruert.serializers import ObjectiveInputSerializer, ObjectiveOutputSerializer
from tiruert.serializers.objective import SnapshotBalanceSerializer
from tiruert.services.declaration_period import DeclarationPeriodService
from tiruert.services.objective import ObjectiveService
from tiruert.services.objective_snapshot import ObjectiveSnapshotService
from tiruert.views.mixins import UnitMixin


@extend_schema(
    parameters=[
        OpenApiParameter(
            name="entity_id",
            type=int,
            location=OpenApiParameter.QUERY,
            description="Authorised entity ID.",
            required=True,
        ),
        OpenApiParameter(
            name="year",
            type=str,
            location=OpenApiParameter.QUERY,
            description="Year of the objectives",
            required=True,
        ),
        OpenApiParameter(
            name="selected_entity_id",
            type=int,
            location=OpenApiParameter.QUERY,
            description=(
                "Target entity ID (admin only). If provided, returns objectives for this entity. "
                "If omitted for admin, returns aggregated objectives for all tiruert-liable entities."
            ),
            required=False,
        ),
    ]
)
class ObjectiveViewSet(UnitMixin, GenericViewSet):
    queryset = Objective.objects.all()
    filterset_class = ObjectiveFilter
    serializer_class = ObjectiveOutputSerializer
    http_method_names = ["get"]
    pagination_class = None

    def get_permissions(self):
        return [HasTiruertRightsObjectives()]

    def initial(self, request, *args, **kwargs):
        """Reset execution cache for each request to avoid concurrency issues."""
        super().initial(request, *args, **kwargs)
        self._execution_cache = {}

    def get_objectives(self, request):
        """Get objectives.

        Behavior depends on the entity type of the authenticated user:
        - Operator: returns objectives for their own entity.
        - Admin/ExternalAdmin: if `selected_entity_id` is provided, returns objectives
          for that specific entity. Otherwise, returns aggregated objectives for all
          tiruert-liable entities.
        """

        data = ObjectiveInputSerializer(data=request.GET)
        if not data.is_valid():
            return Response(data.errors, status=status.HTTP_400_BAD_REQUEST)

        entity = request.entity

        if entity.entity_type in (Entity.ADMIN, Entity.EXTERNAL_ADMIN):
            selected_entity = data.validated_data.get("selected_entity_id")
            if selected_entity:
                # Admin view for a specific entity
                return self._get_objectives_response(request, selected_entity.id)
            else:
                # Admin aggregated view across all tiruert-liable entities
                return self._get_aggregated_objectives(request)
        else:
            # Operator view: own entity
            return self._get_objectives_response(request, entity.id)

    @extend_schema(responses={200: SnapshotBalanceSerializer, 404: None})
    def get_snapshot_balance(self, request):
        """Get snapshot balance for a specific entity and year."""
        data = ObjectiveInputSerializer(data=request.GET)
        data.is_valid(raise_exception=True)

        entity = request.entity
        selected_entity = data.validated_data.get("selected_entity_id")
        if entity.entity_type in (Entity.ADMIN, Entity.EXTERNAL_ADMIN):
            if selected_entity is None:
                raise Http404
            target_entity_id = selected_entity.id
        else:
            target_entity_id = entity.id

        year = data.validated_data["year"]
        snapshot = ObjectiveSnapshot.objects.filter(entity_id=target_entity_id, year=year).first()
        if snapshot is None or snapshot.data_balance is None:
            raise Http404

        return Response(SnapshotBalanceSerializer({"year": year, "results": snapshot.data_balance}).data)

    def _get_objectives_response(self, request, target_entity_id):
        """Build and return objectives response for a single entity."""
        result = self._get_objectives(request, target_entity_id)
        if result is None:
            return Response({}, status=status.HTTP_200_OK)

        serializer = self.get_serializer(result)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def _get_aggregated_objectives(self, request):
        """Aggregate objectives for all tiruert-liable entities (admin view)."""
        year = int(request.GET.get("year"))

        cached = ObjectiveSnapshotService.get_cached_aggregated(year)
        if cached is None:
            return Response(
                {"error": "Aggregated objectives are not yet available. Please try again later."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        serializer = self.get_serializer(cached)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def _get_objectives(self, request, target_entity_id):
        """Internal method to get objectives for a specific entity."""

        query_params = request.GET.copy()
        query_params["entity_id"] = target_entity_id
        requested_year = int(query_params.get("year"))

        if "current_year" not in self._execution_cache:
            self._execution_cache["current_year"] = DeclarationPeriodService.get_current_declaration_year()
        current_year = self._execution_cache["current_year"]

        # Use snapshot for past declaration years if available
        if current_year and requested_year < current_year:
            snapshot_data = ObjectiveSnapshotService.get_snapshot(target_entity_id, requested_year)
            if snapshot_data is not None:
                return snapshot_data

        # Get the declaration period start used by the electrical balance calculation
        if "period" not in self._execution_cache:
            self._execution_cache["period"] = DeclarationPeriodService.get_period_by_year(requested_year)
        period = self._execution_cache["period"]
        if period is None:
            return None
        period_start = period.start_date

        # Objectives (shared across all entities for the same request)
        if "objectives" in self._execution_cache:
            objectives = self._execution_cache["objectives"]
        else:
            objectives = self.filter_queryset(self.get_queryset())
            if not objectives.exists():
                raise Http404("No objectives found.")
            self._execution_cache["objectives"] = objectives

        # MacFossilFuel
        macs = MacFilter(query_params, queryset=MacFossilFuel.objects.all(), request=request).qs
        if not macs.exists():
            return

        # Operations bounded to the period end date (same logic as ObjectiveSnapshotService.compute)
        date_to = make_aware(datetime.combine(period.end_date, time.max))
        operation_filter = OperationFilterForBalance(query_params, queryset=Operation.objects.all(), request=request)
        if not operation_filter.is_valid():
            raise translate_validation(operation_filter.errors)
        operations = operation_filter.qs.filter(created_at__lte=date_to)
        elec_filter = ElecOperationFilterForBalance(query_params, queryset=ElecOperation.objects.all(), request=request)
        if not elec_filter.is_valid():
            raise translate_validation(elec_filter.errors)
        elec_ops = elec_filter.qs.filter(created_at__lte=date_to)

        return ObjectiveService.build_objectives_result(
            objectives, macs, operations, elec_ops, target_entity_id, period_start, year=query_params.get("year")
        )

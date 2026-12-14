from rest_framework.mixins import ListModelMixin
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet

from tiruert.filters import MacFilter
from tiruert.models import MacFossilFuel
from tiruert.permissions import HasTiruertRightsObjectives, HasTiruertWriteRights
from tiruert.serializers.mac_fossil_fuel import AggregatedMacFossilFuelSerializer, MacFossilFuelSerializer
from tiruert.services.mac_fossil_fuel import aggregate_macs

from .mixins import ExcelExportActionMixin, ReplaceActionMixin


class MacFossilFuelViewSet(ExcelExportActionMixin, ReplaceActionMixin, ListModelMixin, GenericViewSet):
    queryset = MacFossilFuel.objects.all().order_by("year", "period", "fuel__nomenclature", "id")
    filterset_class = MacFilter
    serializer_class = MacFossilFuelSerializer
    permission_classes = [HasTiruertRightsObjectives]

    def get_permissions(self):
        if self.action == "replace":
            return [HasTiruertWriteRights()]
        return super().get_permissions()

    def get_serializer_class(self):
        if self.action == "list":
            return AggregatedMacFossilFuelSerializer
        return super().get_serializer_class()

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        groups = aggregate_macs(queryset)
        page = self.paginate_queryset(groups)
        if page is not None:
            return self.get_paginated_response(self.get_serializer(page, many=True).data)
        return Response(self.get_serializer(groups, many=True).data)

from rest_framework.mixins import ListModelMixin
from rest_framework.viewsets import GenericViewSet

from tiruert.filters import MacFilter
from tiruert.models import MacFossilFuel
from tiruert.permissions import HasTiruertRightsObjectives, HasTiruertWriteRights
from tiruert.serializers import MacFossilFuelSerializer
from tiruert.services.mac_fossil_fuel import validate_liter_macs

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

    def filter_queryset(self, queryset):
        queryset = super().filter_queryset(queryset)
        validate_liter_macs(queryset)
        return queryset

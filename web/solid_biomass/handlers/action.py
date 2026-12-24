from solid_biomass.filters import SolidBiomassActionFilter
from solid_biomass.handlers import lookups
from solid_biomass.serializers.action import SolidBiomassActionSerializer
from solid_biomass.serializers.action_excel_import import SolidBiomassActionExcelImportSerializer
from solid_biomass.services.ghg_reduction import annotate_ghg_reduction
from traceability.handlers.action import ActionIndustryHandler
from traceability.models import Industry


class SolidBiomassActionHandler(ActionIndustryHandler):
    industry = Industry.SOLID_BIOMASS
    lookups = lookups
    excel_import_serializer_class = SolidBiomassActionExcelImportSerializer

    @classmethod
    def get_serializer_class(cls):
        return SolidBiomassActionSerializer

    @classmethod
    def get_filterset_class(cls):
        return SolidBiomassActionFilter

    @classmethod
    def enrich_queryset(cls, queryset):
        return annotate_ghg_reduction(queryset)

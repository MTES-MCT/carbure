from solid_biomass.handlers import lookups
from solid_biomass.serializers.action_excel_import import SolidBiomassActionExcelImportSerializer
from solid_biomass.services.ghg_reduction import annotate_ghg_reduction
from traceability.handlers.action import ActionIndustryHandler
from traceability.models import Industry


class SolidBiomassActionHandler(ActionIndustryHandler):
    industry = Industry.SOLID_BIOMASS
    lookups = lookups
    excel_import_serializer_class = SolidBiomassActionExcelImportSerializer

    @classmethod
    def enrich_queryset(cls, queryset, entity):
        return annotate_ghg_reduction(queryset, entity)

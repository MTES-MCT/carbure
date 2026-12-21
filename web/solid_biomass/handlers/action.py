from solid_biomass.handlers import lookups
from solid_biomass.serializers.action_excel_import import SolidBiomassActionExcelImportSerializer
from traceability.handlers.action import ActionIndustryHandler
from traceability.models import Industry


class SolidBiomassActionHandler(ActionIndustryHandler):
    industry = Industry.SOLID_BIOMASS
    lookups = lookups
    excel_import_serializer_class = SolidBiomassActionExcelImportSerializer

from traceability.handlers.action import ActionIndustryHandler
from traceability.models import Industry


class SolidBiomassActionHandler(ActionIndustryHandler):
    industry = Industry.SOLID_BIOMASS

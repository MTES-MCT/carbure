from h2.handlers.action import H2ActionHandler
from solid_biomass.handlers import SolidBiomassActionHandler
from traceability.models import Industry

from .action import ActionIndustryHandler

ACTION_HANDLERS: dict[str, type[ActionIndustryHandler]] = {
    Industry.H2: H2ActionHandler,
    Industry.SOLID_BIOMASS: SolidBiomassActionHandler,
}


def get_action_handler(industry: str) -> ActionIndustryHandler:
    try:
        return ACTION_HANDLERS[industry]()
    except KeyError as exc:
        raise ValueError(f"No action handler registered for industry {industry!r}") from exc

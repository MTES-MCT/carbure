from .enable_entity import EnableEntityActionMixin
from .options import OptionActionMixin
from .stats import EntityStatsActionMixin
from .update_info import UpdateInfoActionMixin


class EntityActionMixin(
    EnableEntityActionMixin,
    OptionActionMixin,
    EntityStatsActionMixin,
    UpdateInfoActionMixin,
):
    pass

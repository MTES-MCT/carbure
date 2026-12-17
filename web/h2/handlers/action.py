import h2.handlers.lookups as lookups
from h2.handlers.authorization import can_transfer, is_h2_admin, is_hrs_holder, is_liable_holder, is_transfer_emitter
from h2.permissions import (
    HasH2AdminRights,
    HasHRSRights,
    HasHRSWriteRights,
    HasTiruertLiableRights,
    HasTiruertLiableWriteRights,
)
from h2.serializers.action_excel_import import H2ActionExcelImportSerializer
from traceability.handlers.action import ActionIndustryHandler
from traceability.models import Action, ActionStatus, Industry


class H2ActionHandler(ActionIndustryHandler):
    industry = Industry.H2

    read_permission = HasHRSRights | HasTiruertLiableRights
    write_permission = HasHRSWriteRights
    admin_permission = HasH2AdminRights

    action_creation_flow = [
        (None, (Action.CONSUME, ActionStatus.PENDING)),
        ((Action.CONSUME, ActionStatus.PENDING), (Action.VALORIZE, ActionStatus.CREATED)),
        ((Action.VALORIZE, ActionStatus.CREATED), (Action.TRANSFER, ActionStatus.PENDING)),
        ((Action.TRANSFER, ActionStatus.ACCEPTED), (Action.TRANSFER, ActionStatus.PENDING)),
    ]

    action_status_authorizations = {
        (Action.CONSUME, ActionStatus.PENDING): is_hrs_holder,
        (Action.CONSUME, ActionStatus.ACCEPTED): is_h2_admin,
        (Action.CONSUME, ActionStatus.REJECTED): is_h2_admin,
        (Action.CONSUME, ActionStatus.BLOCKED): is_h2_admin,
        (Action.VALORIZE, ActionStatus.CREATED): is_h2_admin,
        (Action.TRANSFER, ActionStatus.PENDING): can_transfer,
        (Action.TRANSFER, ActionStatus.ACCEPTED): is_liable_holder,
        (Action.TRANSFER, ActionStatus.REJECTED): is_liable_holder,
        (Action.TRANSFER, ActionStatus.DELETED): is_transfer_emitter,
    }

    lookups = lookups

    excel_import_serializer_class = H2ActionExcelImportSerializer

    @classmethod
    def get_permissions(cls, action: str):
        if action in ("create", "status", "bulk_status"):
            return [(HasHRSWriteRights | HasTiruertLiableWriteRights)()]
        return super().get_permissions(action)

from django.db.models import Q
from django.utils import timezone

from core.models import Entity, EntityAutoJoinPermission, ExternalAdminRights, UserRights


def lock_auto_join_permission(user, target: Entity) -> bool:
    """
    Determines if a user is allowed to automatically join a target entity based on existing permissions.

    Args:
        user: The user for whom to check the permission.
        target: The target entity the user wants to join.

    Returns:
        bool: True if the user is allowed to automatically join the target entity, False otherwise.
    """
    allowed_types = {entity_type for entity_type, _ in EntityAutoJoinPermission.TARGET_ENTITY_TYPES}
    if target.entity_type not in allowed_types:
        return False

    administrations = (
        UserRights.objects.select_for_update()
        .filter(
            user=user,
            entity__entity_type=Entity.EXTERNAL_ADMIN,
            entity__closed_at__isnull=True,
        )
        .exclude(role=UserRights.RO)
        .filter(Q(expiration_date__isnull=True) | Q(expiration_date__gt=timezone.now()))
    )
    administration_ids = list(administrations.order_by("entity_id").values_list("entity_id", flat=True))
    external_rights = list(
        ExternalAdminRights.objects.select_for_update()
        .filter(
            entity_id__in=administration_ids,
            right__in=[right for right, _ in ExternalAdminRights.RIGHTS],
        )
        .order_by("entity_id", "pk")
        .values_list("right", flat=True)
    )
    return (
        EntityAutoJoinPermission.objects.select_for_update()
        .filter(
            external_admin_right__in=external_rights,
            entity_type=target.entity_type,
        )
        .exists()
    )

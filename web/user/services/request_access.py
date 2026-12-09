from django.db.models import Q
from django.utils import timezone

from core.models import Entity, EntityAutoJoinPermission, ExternalAdminRights, UserRights


def _is_auto_join_target(target: Entity) -> bool:
    return target.entity_type in {entity_type for entity_type, _ in EntityAutoJoinPermission.TARGET_ENTITY_TYPES}


def _eligible_administrations():
    return (
        UserRights.objects.filter(
            entity__entity_type=Entity.EXTERNAL_ADMIN,
            entity__closed_at__isnull=True,
        )
        .exclude(role=UserRights.RO)
        .filter(Q(expiration_date__isnull=True) | Q(expiration_date__gt=timezone.now()))
    )


def _valid_external_rights():
    return ExternalAdminRights.objects.filter(right__in=[right for right, _ in ExternalAdminRights.RIGHTS])


def _auto_join_permissions(target: Entity):
    return EntityAutoJoinPermission.objects.filter(entity_type=target.entity_type)


def eligible_user_ids(target: Entity):
    """Return a queryset of user IDs eligible for automatic access to the target."""
    if not _is_auto_join_target(target):
        return UserRights.objects.none().values_list("user_id", flat=True)

    mapped_rights = _auto_join_permissions(target).values_list("external_admin_right", flat=True)
    administration_ids = (
        _valid_external_rights()
        .filter(
            right__in=mapped_rights,
        )
        .values_list("entity_id", flat=True)
    )
    return _eligible_administrations().filter(entity_id__in=administration_ids).values_list("user_id", flat=True).distinct()


def lock_auto_join_permission(user, target: Entity) -> bool:
    """
    Determines if a user is allowed to automatically join a target entity based on existing permissions.

    Args:
        user: The user for whom to check the permission.
        target: The target entity the user wants to join.

    Returns:
        bool: True if the user is allowed to automatically join the target entity, False otherwise.
    """
    if not _is_auto_join_target(target):
        return False

    administrations = _eligible_administrations().select_for_update().filter(user=user)
    administration_ids = list(administrations.order_by("entity_id").values_list("entity_id", flat=True))
    external_rights = list(
        _valid_external_rights()
        .select_for_update()
        .filter(entity_id__in=administration_ids)
        .order_by("entity_id", "pk")
        .values_list("right", flat=True)
    )
    return _auto_join_permissions(target).select_for_update().filter(external_admin_right__in=external_rights).exists()

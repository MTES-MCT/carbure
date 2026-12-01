from django.db.models import Q

from core.models import Entity, ExternalAdminRights


def get_administrated_entities(admin_entity: Entity):
    if admin_entity.entity_type not in [Entity.ADMIN, Entity.EXTERNAL_ADMIN]:
        raise Exception("Entity is not admin")

    administrated_entities = Entity.objects.all()

    # limit entities for DGAC
    if admin_entity.has_external_admin_right("AIRLINE"):
        administrated_entities = administrated_entities.filter(entity_type=Entity.AIRLINE)

    # limit entities for Elec stuff
    if admin_entity.has_external_admin_right("ELEC"):
        administrated_entities = administrated_entities.filter(
            Q(entity_type=Entity.CPO) | Q(is_tiruert_liable=True, has_elec=True)
        )

    # limit entities for H2
    if admin_entity.has_external_admin_right(ExternalAdminRights.H2):
        administrated_entities = administrated_entities.filter(entity_type=Entity.HRS)

    return administrated_entities

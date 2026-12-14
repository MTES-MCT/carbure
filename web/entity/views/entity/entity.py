from rest_framework.viewsets import ViewSet

from core.models import Entity, ExternalAdminRights, UserRights
from core.permissions import HasAdminRights, HasUserRights
from core.serializers import EntitySerializer

from .mixins import EntityActionMixin


class EntityViewSet(ViewSet, EntityActionMixin):
    queryset = Entity.objects.all()
    serializer_class = EntitySerializer
    lookup_field = "id"

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [
                HasAdminRights(
                    allow_external=[
                        ExternalAdminRights.AIRLINE,
                        ExternalAdminRights.ELEC,
                        ExternalAdminRights.DOUBLE_COUNTING,
                        ExternalAdminRights.TRANSFERRED_ELEC,
                        ExternalAdminRights.DREAL,
                        ExternalAdminRights.ADEME,
                        ExternalAdminRights.H2,
                    ]
                )
            ]

        if self.action == "create":
            return [
                HasAdminRights(
                    allow_role=[UserRights.RW, UserRights.ADMIN],
                    allow_external=[
                        ExternalAdminRights.AIRLINE,
                        ExternalAdminRights.ELEC,
                        ExternalAdminRights.DOUBLE_COUNTING,
                        ExternalAdminRights.DREAL,
                        ExternalAdminRights.H2,
                    ],
                )
            ]

        if self.action == "enable_entity":
            return [
                HasAdminRights(
                    allow_external=[
                        ExternalAdminRights.AIRLINE,
                        ExternalAdminRights.ELEC,
                        ExternalAdminRights.H2,
                        ExternalAdminRights.DREAL,
                    ],
                    allow_role=[UserRights.ADMIN, UserRights.RW],
                )
            ]

        if self.action in ["direct_deliveries", "elec", "release_for_consumption", "stocks", "trading", "preferred_unit"]:
            return [
                HasUserRights(
                    entity_type=[Entity.PRODUCER, Entity.OPERATOR, Entity.TRADER],
                    role=[UserRights.ADMIN, UserRights.RW],
                ),
            ]

        if self.action in ["get_entity_stats", "update_entity_info"]:
            return [HasUserRights(role=[UserRights.ADMIN, UserRights.RW])]

        return super().get_permissions()

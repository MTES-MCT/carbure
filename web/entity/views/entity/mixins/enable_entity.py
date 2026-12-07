from drf_spectacular.utils import OpenApiParameter, OpenApiTypes, extend_schema
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.response import Response

from core.models import Entity
from entity.services.enable_entity import enable_entity as enable_entity_service


class EmptyResponseSerializer(serializers.Serializer):
    empty = serializers.CharField(required=False)


class EnableEntityActionMixin:
    @extend_schema(
        parameters=[
            OpenApiParameter(
                "entity_id",
                OpenApiTypes.INT,
                OpenApiParameter.QUERY,
                description="The id of the admin entity enabling the company",
                required=True,
            ),
        ],
        request=EmptyResponseSerializer,
        responses=EmptyResponseSerializer,
    )
    @action(
        methods=["post"],
        detail=True,
        url_path="enable",
        url_name="admin-enable",
    )
    def enable_entity(self, request, id=None):
        try:
            entity_to_enable = request.entity.get_allowed_entities().get(pk=id)
        except Entity.DoesNotExist:
            return Response({}, status=status.HTTP_400_BAD_REQUEST)

        enable_entity_service(entity_to_enable, request)

        return Response({}, status=status.HTTP_200_OK)

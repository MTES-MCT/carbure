from decimal import Decimal

from django.db import transaction
from django.db.models import Q, Sum
from django.db.models.functions import Coalesce
from django.utils.decorators import decorator_from_middleware, method_decorator
from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.mixins import DestroyModelMixin, ListModelMixin, RetrieveModelMixin
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet

from core.filters import FiltersActionFactory
from core.pagination import MetadataPageNumberPagination
from traceability.exceptions import ActionNotDeletableError
from traceability.handlers.action import ActionIndustryHandler
from traceability.middlewares import ActionHandlerMiddleware
from traceability.models import Action, ActionStatus
from traceability.schema import ActionSchemaFilter, ActionSchemaSerializer
from traceability.serializers.action import ActionQuerySerializer
from traceability.serializers.action_status import (
    ActionStatusAuthorizationSerializer,
    BulkActionStatusResponseSerializer,
    BulkActionStatusSerializer,
)
from traceability.serializers.creation import ActionCreateRequestSerializer
from traceability.serializers.creation.authorization import ActionAuthorizationSerializer
from traceability.services.delete import delete_action
from traceability.services.inherited_fields import attach_inherited_fields
from traceability.services.parent_chain import annotate_parent_chain
from traceability.views.mixins import ExcelImportActionMixin, ExcelTemplateActionMixin, YearsActionMixin


class ActionPagination(MetadataPageNumberPagination):
    """Sum of stored quantities over the filtered queryset, before the page slice.

    Units are ignored: ``quantity`` values are added as stored.
    """

    aggregate_fields = {
        "total_quantity": Coalesce(Sum("quantity"), Decimal("0")),
    }

    def get_paginated_response_schema(self, schema):
        response_schema = super().get_paginated_response_schema(schema)
        # The parent types every aggregate as a number. This sum is a Decimal,
        # and DRF serializes decimals as strings.
        response_schema["properties"]["total_quantity"] = {
            "type": "string",
            "format": "decimal",
        }
        return response_schema


@extend_schema(
    parameters=[
        OpenApiParameter(
            name="entity_id",
            type=int,
            location=OpenApiParameter.QUERY,
            description="Authorised entity ID.",
            required=True,
        ),
        ActionQuerySerializer,
    ]
)
@extend_schema_view(
    list=extend_schema(responses=ActionSchemaSerializer),
    retrieve=extend_schema(responses=ActionSchemaSerializer),
)
@method_decorator(decorator_from_middleware(ActionHandlerMiddleware), name="dispatch")
class ActionViewset(
    YearsActionMixin,
    ExcelTemplateActionMixin,
    ExcelImportActionMixin,
    FiltersActionFactory(),
    ListModelMixin,
    RetrieveModelMixin,
    DestroyModelMixin,
    GenericViewSet,
):
    queryset = Action.objects.all()
    serializer_class = ActionSchemaSerializer
    filterset_class = ActionSchemaFilter
    pagination_class = ActionPagination
    search_fields = ["holder__name", "material__name", "carbure_id", "pos_id"]

    def get_handler(self):
        # prevent DRF from raising an exception when generating the schema
        return getattr(self.request, "handler", None) or ActionIndustryHandler()

    def get_permissions(self):
        return self.get_handler().get_permissions(self.action)

    def get_serializer_class(self):
        # special handling for when generating types
        if getattr(self, "swagger_fake_view", False):
            return self.serializer_class
        return self.get_handler().get_serializer_class()

    def get_filterset_class(self):
        # special handling for when generating types
        if getattr(self, "swagger_fake_view", False):
            return self.filterset_class
        return self.get_handler().get_filterset_class()

    def get_queryset(self):
        queryset = self.scope_queryset(self.queryset)
        if self.request.method in ("GET", "HEAD"):
            queryset = self.request.handler.enrich_queryset(queryset)
        if self.action == "status":
            return queryset.select_for_update()
        return queryset

    def scope_queryset(self, queryset):
        queryset = queryset.filter(industry=self.request.handler.industry)
        permission = self.request.handler.admin_permission
        if permission is not None and permission().has_permission(self.request, self):
            return queryset
        return queryset.filter(Q(holder=self.request.entity) | Q(parent__holder=self.request.entity))

    def enrich_actions(self, actions: list[Action]) -> list[Action]:
        """Reload selected actions with common and industry annotations.

        Run the parent walk after pagination: MySQL rejects LIMIT inside it.
        Only the supplied ids are reloaded, in the same order.
        """
        if not actions:
            return actions

        ids = [action.pk for action in actions]
        queryset = self.request.handler.enrich_queryset(self.queryset.filter(pk__in=ids))
        annotated = {action.pk: action for action in annotate_parent_chain(queryset)}
        ordered = [annotated[pk] for pk in ids]
        return attach_inherited_fields(ordered)

    def get_object(self):
        action = super().get_object()
        if self.action == "retrieve":
            return self.enrich_actions([action])[0]
        return action

    def paginate_queryset(self, queryset):
        page = super().paginate_queryset(queryset)
        if not page:
            return page

        # origin_material has already reduced this queryset to the matching ids.
        return self.enrich_actions(page)

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["entity"] = getattr(self.request, "entity", None)
        context["handler"] = getattr(self.request, "handler", None)
        return context

    @extend_schema(
        request=ActionCreateRequestSerializer,
        description="Create an action.",
    )
    def create(self, request, *args, **kwargs):
        context = self.get_serializer_context()

        # Validate the request data against the authorization rules
        authorization_serializer = ActionAuthorizationSerializer(data=request.data, context=context)
        authorization_serializer.is_valid(raise_exception=True)

        # Get the serializer class for the action type, throw an error if the action type is not supported
        action_type = authorization_serializer.validated_data["type"]
        serializer_class = request.handler.get_action_creation_serializers().get(action_type)

        if serializer_class is None:
            raise ValidationError({"type": _("Ce type d'action ne peut pas être créé.")})

        parent = authorization_serializer.validated_data.get("parent")

        if parent is None:
            # Nothing to lock. Reject the body before opening a transaction.
            serializer = serializer_class(data=request.data, context=context)
            serializer.is_valid(raise_exception=True)
            with transaction.atomic():
                action = serializer.save()
                ActionStatus.objects.create(action=action, status=serializer.validated_data["status"])
        else:
            # quantity_available sums the children. Hold the parent lock while it is read.
            with transaction.atomic():
                Action.unannotated.select_for_update().filter(pk=parent.pk).first()
                serializer = serializer_class(data=request.data, context=context)
                serializer.is_valid(raise_exception=True)
                action = serializer.save()
                ActionStatus.objects.create(action=action, status=serializer.validated_data["status"])

        action = self.enrich_actions([action])[0]

        return Response(self.get_serializer(action).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        request=ActionStatusAuthorizationSerializer,
        responses={200: ActionStatusAuthorizationSerializer, 400: None, 403: None, 404: None},
        description="Change an action's status.",
    )
    @action(detail=True, methods=["post"])
    def status(self, request, *args, **kwargs):
        with transaction.atomic():
            action = self.get_object()
            serializer = ActionStatusAuthorizationSerializer(
                action, data=request.data, context=self.get_serializer_context()
            )
            serializer.is_valid(raise_exception=True)
            ActionStatus.objects.create(action=action, status=serializer.validated_data["status"])

        return Response(serializer.validated_data)

    @extend_schema(
        operation_id="traceability_actions_bulk_status_create",
        request=BulkActionStatusSerializer,
        responses={200: BulkActionStatusResponseSerializer, 400: None, 403: None},
        description="Change the status of several actions. One refusal writes nothing.",
    )
    @action(detail=False, methods=["post"], url_path="status", url_name="bulk-status")
    def bulk_status(self, request, *args, **kwargs):
        body = BulkActionStatusSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        target = body.validated_data["status"]
        ids = body.validated_data["ids"]

        with transaction.atomic():
            # Model equality is the primary key, so a join that repeats a row collapses here.
            ordered = list(dict.fromkeys(self.get_queryset().filter(pk__in=ids).select_for_update().order_by("pk")))
            if {action.pk for action in ordered} != set(ids):
                raise ValidationError({"ids": _("Certaines actions sont introuvables.")})

            context = self.get_serializer_context()
            for action in ordered:
                serializer = ActionStatusAuthorizationSerializer(action, data={"status": target}, context=context)
                serializer.is_valid(raise_exception=True)

            ActionStatus.objects.bulk_create([ActionStatus(action=action, status=target) for action in ordered])

        return Response({"status": target, "count": len(ordered)})

    def perform_destroy(self, instance):
        try:
            delete_action(instance)
        except ActionNotDeletableError as exc:
            raise ValidationError() from exc

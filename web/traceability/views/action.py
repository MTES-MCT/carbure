from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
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
from traceability.filters import ActionFilter
from traceability.handlers.action import ActionIndustryHandler
from traceability.middlewares import ActionHandlerMiddleware
from traceability.models import Action, ActionStatus
from traceability.serializers.action import ActionCountsSerializer, ActionQuerySerializer, ActionSerializer
from traceability.serializers.action_status import ActionStatusAuthorizationSerializer
from traceability.serializers.creation import ActionCreateRequestSerializer
from traceability.serializers.creation.authorization import ActionAuthorizationSerializer
from traceability.services.combinations import count_combinations, match_any_combination, parse_combinations
from traceability.services.delete import delete_action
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


COMBINATIONS_PARAMETER = OpenApiParameter(
    name="combinations",
    type=str,
    location=OpenApiParameter.QUERY,
    required=False,
    description=(
        "JSON list of filter objects, OR'd together. Each object accepts every list filter. "
        "The other query filters apply afterwards, even when a filter is also inside a combination."
    ),
)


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
@extend_schema_view(list=extend_schema(parameters=[COMBINATIONS_PARAMETER]))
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
    serializer_class = ActionSerializer
    filterset_class = ActionFilter
    pagination_class = ActionPagination
    search_fields = ["holder__name", "carbure_id", "pos_id"]

    def get_permissions(self):
        # prevent DRF from raising an exception when generating the schema
        handler = getattr(self.request, "handler", None) or ActionIndustryHandler()
        return handler.get_permissions(self.action)

    def get_queryset(self):
        queryset = self.request.handler.scope_queryset(self.request, self.queryset)
        if self.action == "status":
            return queryset.select_for_update()
        return queryset

    def filter_queryset(self, queryset):
        raw = self.request.query_params.get("combinations")
        if raw:
            queryset = match_any_combination(queryset, parse_combinations(raw), self.request)
        return super().filter_queryset(queryset)

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="combinations",
                type=str,
                location=OpenApiParameter.QUERY,
                required=True,
                description=COMBINATIONS_PARAMETER.description,
            )
        ],
        filters=True,
        responses={200: ActionCountsSerializer},
        description="Count each combination. One number per combination, in the same order.",
    )
    @action(detail=False, methods=["get"], url_path="counts")
    def counts(self, request):
        combinations = parse_combinations(request.query_params.get("combinations"))
        queryset = super().filter_queryset(self.get_queryset())
        counts = count_combinations(queryset, combinations, request)
        return Response(ActionCountsSerializer({"counts": counts}).data)

    def get_object(self):
        action = super().get_object()
        if self.action == "retrieve":
            return Action.annotate_actions([action])[0]
        return action

    def paginate_queryset(self, queryset):
        page = super().paginate_queryset(queryset)
        if not page:
            return page

        # origin_material has already reduced this queryset to the matching ids.
        return Action.annotate_actions(page)

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["entity"] = getattr(self.request, "entity", None)
        context["handler"] = getattr(self.request, "handler", None)
        return context

    @extend_schema(
        request=ActionCreateRequestSerializer,
        responses={201: ActionSerializer, 400: None, 403: None},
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

        action = Action.annotate_actions([action])[0]

        return Response(ActionSerializer(action, context=context).data, status=status.HTTP_201_CREATED)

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

    def perform_destroy(self, instance):
        try:
            delete_action(instance)
        except ActionNotDeletableError as exc:
            raise ValidationError() from exc

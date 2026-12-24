from django_filters import FilterSet, OrderingFilter
from rest_framework.serializers import Serializer

from traceability.handlers.registry import ACTION_HANDLERS

__all__ = ["build_action_schema_serializer", "build_action_schema_filter"]


def build_action_schema_serializer() -> type[Serializer]:
    """Compose additive serializers sharing the same Meta options."""

    serializer_classes = [handler.get_serializer_class() for handler in ACTION_HANDLERS.values()]
    classes = tuple(dict.fromkeys(serializer_classes))

    if not classes:
        raise ValueError("At least one serializer class is required.")

    bases = tuple(cls for cls in classes if not any(other is not cls and issubclass(other, cls) for other in classes))
    return type("ActionSchemaSerializer", bases, {"__module__": __name__})


ActionSchemaSerializer = build_action_schema_serializer()


def build_action_schema_filter() -> type[FilterSet]:
    """Compose additive filtersets and combine their ordering_fields."""

    filterset_classes = [handler.get_filterset_class() for handler in ACTION_HANDLERS.values()]
    classes = tuple(dict.fromkeys(filterset_classes))

    if not classes:
        raise ValueError("At least one filterset class is required.")

    bases = tuple(cls for cls in classes if not any(other is not cls and issubclass(other, cls) for other in classes))
    ordering_fields = tuple(dict.fromkeys(field for cls in classes for field in getattr(cls, "ordering_fields", ())))
    attributes = {"__module__": __name__}
    if ordering_fields:
        attributes.update(
            ordering_fields=ordering_fields,
            order_by=OrderingFilter(fields=ordering_fields),
        )

    return type("ActionSchemaFilter", bases, attributes)


ActionSchemaFilter = build_action_schema_filter()

import django_filters
from django import forms
from drf_spectacular.utils import OpenApiExample, OpenApiParameter, extend_schema, extend_schema_field
from rest_framework.decorators import action
from rest_framework.response import Response


def FiltersActionFactory():
    class FiltersActionMixin:
        @classmethod
        def _get_available_filter_fields_static(cls, filterset_class, queryset):
            """
            Static version to get available filter fields from the filterset.
            Used in __init_subclass__.
            """
            # Create a temporary instance of the filterset to access its filters
            filterset = filterset_class({}, queryset=queryset)

            # Get the names of the filters, excluding those with custom methods
            available_filters = []
            excluded_filters = ["entity_id"]
            for filter_name, filter_obj in filterset.filters.items():
                if not filter_obj.method and filter_name not in excluded_filters:
                    available_filters.append(filter_name)

            return sorted(available_filters)

        def __init_subclass__(cls, **kwargs):
            """
            Called automatically when a class inherits from this mixin.
            Automatically configures the schema with available filters.
            """
            super().__init_subclass__(**kwargs)

            # Check if the class has a filterset_class
            if hasattr(cls, "filterset_class") and cls.filterset_class:
                try:
                    # Get a queryset to create the filterset
                    if hasattr(cls, "queryset") and cls.queryset is not None:
                        queryset = cls.queryset
                    elif hasattr(cls, "model") and cls.model:
                        queryset = cls.model.objects.all()
                    else:
                        print(f"Cannot configure dynamic filters for {cls.__name__}: no queryset or model found")
                        return

                    # Use the static method to get available filters
                    available_filters = cls._get_available_filter_fields_static(cls.filterset_class, queryset)

                    # Create the decorator with dynamic enum
                    schema_decorator = extend_schema(
                        filters=True,
                        parameters=[
                            OpenApiParameter(
                                name="filter",
                                type=str,
                                location=OpenApiParameter.QUERY,
                                description="Filter string to apply",
                                required=True,
                                enum=available_filters,
                            ),
                        ],
                        examples=[
                            OpenApiExample(
                                "Example of filters response.",
                                value=available_filters[:5] if len(available_filters) > 5 else available_filters,
                                request_only=False,
                                response_only=True,
                            ),
                        ],
                        responses={
                            200: {
                                "type": "array",
                                "items": {
                                    "type": "string",
                                },
                            },
                        },
                    )

                    # Apply the schema to the filters method
                    if hasattr(cls, "filters") and callable(cls.filters):
                        cls.filters = schema_decorator(cls.filters)

                except Exception as e:
                    print(f"Error configuring dynamic filters for {cls.__name__}: {e}")

        def get_available_filter_fields(self):
            """
            Get dynamically the list of available filter fields from the filterset class.
            """
            qs = self.get_queryset()
            filterset_class = self.filterset_class
            if hasattr(self, "get_filterset_class"):
                filterset_class = self.get_filterset_class()
            return self._get_available_filter_fields_static(filterset_class, qs)

        @action(methods=["get"], detail=False)
        def filters(self, request):
            filter_param = request.query_params.get("filter")
            if not filter_param:
                raise Exception("No filter was specified")

            # Check if filter_param is valid
            available_filters = self.get_available_filter_fields()
            if filter_param not in available_filters:
                raise Exception(f"Filter '{filter_param}' not found. Available filters: {available_filters}")

            # Remove filter param and create filterset
            query_params = request.GET.copy()
            query_params.pop(filter_param, None)
            filterset_class = self.get_filterset_class() if hasattr(self, "get_filterset_class") else self.filterset_class
            filterset = filterset_class(query_params, queryset=self.get_queryset(), request=request)

            # Get DB field from FilterSet programmatically
            filter_obj = filterset.filters.get(filter_param)

            # This action reads a column of the queryset. Some filters are not a column
            # and compute their options another way.
            # See traceability/filters/recursive.py (RecursiveColumnFilter.distinct_values).
            if hasattr(filter_obj, "distinct_values"):
                values = filter_obj.distinct_values(filterset.qs)
            else:
                values = filterset.qs.values_list(filter_obj.field_name, flat=True)
                values = values.distinct().order_by(filter_obj.field_name)
            return Response([v for v in values if v is not None])

    return FiltersActionMixin


class TypedMultipleChoiceFieldWithNullLabel(forms.TypedMultipleChoiceField):
    """
    TypedMultipleChoiceField with null_label for drf-spectacular compatibility.
    drf-spectacular introduces regression in https://github.com/tfranzel/drf-spectacular/pull/1450,
    and fixed in https://github.com/tfranzel/drf-spectacular/pull/1469 but not released yet.
    This field is a workaround to fix the issue.
    """

    null_label = None


class MultipleChoiceFieldWithNullLabel(forms.MultipleChoiceField):
    """
    MultipleChoiceField with null_label for drf-spectacular compatibility.
    It also skips static choices validation for dynamic filters.
    """

    null_label = None

    def validate(self, value):
        # Keep default required/empty checks but skip static choices validation.
        forms.Field.validate(self, value)

    def valid_value(self, value):
        return True


class MultipleBooleanFilter(django_filters.TypedMultipleChoiceFilter):
    """
    Use this filter for boolean filtering, it will automatically give you True/False checks
    and allows you to have both selected at the same time.
    """

    field_class = TypedMultipleChoiceFieldWithNullLabel

    def __init__(self, field_name, **kwargs):
        super().__init__(
            field_name=field_name,
            coerce=MultipleBooleanFilter.strtobool,
            choices=[("true", "True"), ("false", "False")],
            **kwargs,
        )

    @staticmethod
    def strtobool(val: str) -> bool:
        return val.lower() == "true"


@extend_schema_field(str)
class MultiValueInFilter(django_filters.MultipleChoiceFilter):
    """
    Filter using all values provided for a query parameter (QueryDict.getlist)
    and applying an __in lookup on the configured field.
    """

    field_class = MultipleChoiceFieldWithNullLabel

    def __init__(self, *args, **kwargs):
        self.query_param = kwargs.pop("query_param", None)
        self.apply_distinct = kwargs.pop("distinct", False)
        kwargs.setdefault("choices", ())
        super().__init__(*args, **kwargs)

    def _get_query_param_name(self):
        if self.query_param:
            return self.query_param

        parent = getattr(self, "parent", None)
        if parent is not None:
            for filter_name, filter_obj in parent.filters.items():
                if filter_obj is self:
                    return filter_name

        return self.field_name

    def filter(self, qs, value):
        if self.method is not None:
            return super().filter(qs, value)

        data = getattr(self.parent, "data", None)
        key = self._get_query_param_name()

        if hasattr(data, "getlist"):
            values = [value for value in data.getlist(key) if value not in [None, ""]]
        elif data and key in data:
            raw_value = data.get(key)
            if isinstance(raw_value, (list, tuple, set)):
                values = [value for value in raw_value if value not in [None, ""]]
            else:
                values = [] if raw_value in [None, ""] else [raw_value]
        else:
            values = []

        if not values:
            return qs

        qs = qs.filter(**{f"{self.field_name}__in": values})
        if self.apply_distinct:
            qs = qs.distinct()
        return qs


class AllAnnotatedValuesMultipleFilter(django_filters.MultipleChoiceFilter):
    """
    A modified version of AllValuesMultipleFilter that allows adding annotation to the current query
    and filtering on the obtained values. It is compatible with the FiltersActionMixin.

    Usage:

    class TicketSourceFilter(django_filters.FilterSet):

        supplier = AllAnnotatedValuesMultipleFilter(
            field_name="supplier",
            annotation=Coalesce(
                "parent_lot__carbure_supplier__name",
                "parent_lot__unknown_supplier",
                "parent_ticket__supplier__name",
            ),
        )

    """

    def __init__(self, *args, **kwargs):
        self.annotation = kwargs.pop("annotation")
        super().__init__(*args, **kwargs)

    @property
    def field(self):
        qs = self.model._default_manager.distinct()
        qs = self.annotate(qs)
        qs = qs.order_by(self.field_name).values_list(self.field_name, flat=True)
        self.extra["choices"] = [(o, o) for o in qs]
        return super().field

    def filter(self, qs, value):
        qs = self.annotate(qs)
        return super().filter(qs, value)

    def annotate(self, qs):
        annotation = {self.field_name: self.annotation}
        return qs.annotate(**annotation)

from django_filters import BooleanFilter, ChoiceFilter, MultipleChoiceFilter, OrderingFilter

from core.filters import MultiValueInFilter
from traceability.filters.recursive import OriginMaterialFilter, RecursiveFilterSet
from traceability.models import Action, ActionStatus


class CategoryFilter(MultiValueInFilter):
    """Only classifications representing a category without group or subcategory."""

    def filter(self, queryset, value):
        filtered = super().filter(queryset, value)
        if filtered is queryset:
            return filtered
        return filtered.filter(material__classification__group="", material__classification__subcategory="")

    def distinct_values(self, queryset):
        return (
            queryset.filter(material__classification__group="", material__classification__subcategory="")
            .exclude(material__classification__category="")
            .values_list(self.field_name, flat=True)
            .distinct()
            .order_by(self.field_name)
        )


class ActionFilter(RecursiveFilterSet):
    # MultipleChoiceFilter defaults to distinct=True to collapse rows duplicated by
    # relation joins. These fields are plain Action columns, so the filter never
    # duplicates rows: DISTINCT only forced the pagination COUNT to deduplicate
    # every selected column, for the same total.
    year = MultiValueInFilter(
        field_name="working_date__year",
        help_text="Filter actions by working date year.",
    )
    period = MultiValueInFilter(field_name="period")
    type = MultipleChoiceFilter(field_name="type", choices=Action.TYPES, distinct=False)
    status = MultipleChoiceFilter(field_name="status", choices=ActionStatus.STATUSES, distinct=False)
    sender = MultiValueInFilter(field_name="parent__holder__name")
    recipient = MultiValueInFilter(field_name="holder__name")
    # recipient: the caller holds the row. sender: the caller holds the parent, and not the row.
    # Absent skips this cut. Any other value is rejected.
    side = ChoiceFilter(
        choices=(
            ("recipient", "recipient"),
            ("sender", "sender"),
        ),
        method="filter_side",
    )
    material = MultiValueInFilter(field_name="material__code")
    category = CategoryFilter(field_name="material__classification__category")
    site = MultiValueInFilter(field_name="site__name")
    shipping_method = MultipleChoiceFilter(field_name="shipping_method", choices=Action.SHIPPING_METHODS, distinct=False)
    origin_material = OriginMaterialFilter()
    # true keeps quantity_available > 0, false keeps = 0. Absent skips the cutoff.
    quantity_available = BooleanFilter(method="filter_quantity_available")

    def filter_quantity_available(self, queryset, name, value):
        if value:
            return queryset.filter(quantity_available__gt=0)
        return queryset.filter(quantity_available=0)

    def filter_side(self, queryset, name, value):
        entity = getattr(self.request, "entity", None)
        if entity is None:
            return queryset.none()
        if value == "recipient":
            return queryset.filter(holder=entity)
        return queryset.filter(parent__holder=entity).exclude(holder=entity)

    order_by = OrderingFilter(
        fields=(
            # The label starts with the year and the industry, so the primary key keeps the order.
            ("id", "carbure_id"),
            ("pos_id", "pos_id"),
            ("holder__name", "holder"),
            ("material__name", "material"),
            ("quantity", "quantity"),
            ("site__name", "site"),
            ("shipping_distance", "shipping_distance"),
            ("status", "status"),
            ("working_date", "working_date"),
        )
    )

    class Meta:
        model = Action
        fields = []

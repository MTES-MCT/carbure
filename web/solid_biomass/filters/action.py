from django_filters import OrderingFilter

from traceability.filters import ActionFilter


class SolidBiomassActionFilter(ActionFilter):
    ordering_fields = (
        *ActionFilter.ordering_fields,
        ("ghg_reduction_heat", "ghg_reduction_heat"),
        ("ghg_reduction_electricity", "ghg_reduction_electricity"),
        ("ghg_reduction_sort_key", "ghg_reduction_sort_key"),
    )
    order_by = OrderingFilter(fields=ordering_fields)

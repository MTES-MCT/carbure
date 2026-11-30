from django_filters import AllValuesMultipleFilter, FilterSet, MultipleChoiceFilter, NumberFilter

from biomethane.models.biomethane_annual_declaration import BiomethaneAnnualDeclaration
from biomethane.models.biomethane_contract import BiomethaneContract
from core.filters import MultipleBooleanFilter
from core.models import Entity


class BiomethaneAdminAnnualDeclarationFilter(FilterSet):
    tariff_reference = MultipleChoiceFilter(
        field_name="biomethane_contract__tariff_reference",
        choices=BiomethaneContract.TARIFF_REFERENCE_CHOICES,
    )

    department = AllValuesMultipleFilter(field_name="biomethane_production_unit__department__code_dept")
    status = MultipleChoiceFilter(
        field_name="_computed_status",
        choices=BiomethaneAnnualDeclaration.ADMIN_DASHBOARD_STATUS_CHOICES,
    )
    year = NumberFilter(method="ignore_year", required=True)

    producer = AllValuesMultipleFilter(field_name="name", lookup_expr="exact", required=False)
    is_red_ii = MultipleBooleanFilter(field_name="is_red_ii")

    def ignore_year(self, queryset, name, value):
        return queryset

    class Meta:
        model = Entity
        fields = []

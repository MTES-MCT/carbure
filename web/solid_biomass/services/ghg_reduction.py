"""RED Annex VI, part B: queryable GHG savings for solid biomass lots.

See ``solid_biomass/docs/ghg_reduction.md`` for formulas and units.
"""

from decimal import Decimal

from django.db.models import Case, DecimalField, F, FloatField, Q, QuerySet, Value, When
from django.db.models.functions import Cast, Coalesce

from solid_biomass.models import EnergyInstallation
from traceability.models import Action, Industry


def annotate_ghg_reduction(
    queryset: QuerySet[Action],
    *,
    heat_reference: Decimal = Decimal("80"),
    electricity_reference: Decimal = Decimal("183"),
) -> QuerySet[Action]:
    """Annotate solid biomass lots with GHG reductions using each action's site."""
    if heat_reference not in (80, 124) or electricity_reference not in (183, 212):
        raise ValueError("RED fossil comparators must be 80/124 for heat and 183/212 for electricity.")

    installation = "site__energyinstallation"
    thermal_efficiency = F(f"{installation}__thermal_efficiency") / 100.0
    electrical_efficiency = F(f"{installation}__electrical_efficiency") / 100.0
    temperature = F(f"{installation}__useful_temperature")
    # B.1.d: T0 = 273.15 K; useful_temperature is stored in degrees Celsius.
    carnot = temperature / (temperature + 273.15)
    denominator = electrical_efficiency + carnot * thermal_efficiency

    def valid_efficiency(field):
        return Q(**{f"{installation}__{field}__gt": 0, f"{installation}__{field}__lte": 100})

    cogeneration = (
        Q(**{f"{installation}__production_type": EnergyInstallation.COGENERATION})
        & valid_efficiency("thermal_efficiency")
        & valid_efficiency("electrical_efficiency")
        & Q(**{f"{installation}__useful_temperature__gt": 0})
    )
    output_field = DecimalField(max_digits=32, decimal_places=12)
    # Annex VI B.1.a. Action.ei belongs to hydrogen, not biomass.
    emissions = F("eec") + F("el") + F("ep") + F("etd") + F("eu") - F("esca") - F("eccs") - F("eccr")
    emissions = Cast(emissions, output_field=FloatField())

    def reduction(production_type, efficiency_field, efficiency, reference, cogeneration_factor):
        eligible = Q(industry=Industry.SOLID_BIOMASS, parent__isnull=True)
        single_output = Q(**{f"{installation}__production_type": production_type}) & valid_efficiency(efficiency_field)
        return Case(
            When(
                eligible & single_output,
                then=Cast(100.0 - emissions * 100.0 / (efficiency * float(reference)), output_field=output_field),
            ),
            When(
                eligible & cogeneration,
                then=Cast(
                    100.0 - emissions * 100.0 * cogeneration_factor / (denominator * float(reference)),
                    output_field=output_field,
                ),
            ),
            default=Value(None, output_field=output_field),
            output_field=output_field,
        )

    queryset = queryset.annotate(
        ghg_reduction_heat=reduction(
            EnergyInstallation.HEAT, "thermal_efficiency", thermal_efficiency, heat_reference, carnot
        ),
        ghg_reduction_electricity=reduction(
            EnergyInstallation.ELECTRICITY, "electrical_efficiency", electrical_efficiency, electricity_reference, Value(1.0)
        ),
    )
    zero = Value(Decimal("0"), output_field=output_field)
    return queryset.annotate(
        ghg_reduction_sort_key=Case(
            When(ghg_reduction_heat__isnull=True, ghg_reduction_electricity__isnull=True, then=Value(None)),
            default=Coalesce("ghg_reduction_heat", zero) + Coalesce("ghg_reduction_electricity", zero),
            output_field=output_field,
        )
    )

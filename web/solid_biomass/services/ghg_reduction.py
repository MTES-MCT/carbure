"""RED Annex VI, part B: queryable GHG savings for solid biomass lots.

See ``solid_biomass/docs/ghg_reduction.md`` for formulas and units.
"""

from decimal import Decimal

from django.db.models import Case, DecimalField, F, QuerySet, Value, When
from django.db.models.functions import Cast

from core.models import Entity
from solid_biomass.models import EnergyInstallation
from traceability.models import Action, Industry


def _efficiency(value: float | None) -> Decimal | None:
    if value is None:
        return None
    efficiency = Decimal(str(value))
    if not efficiency.is_finite() or not 0 < efficiency <= 100:
        return None
    return efficiency / 100


def _reduction_coefficients(
    entity: Entity, heat_reference: Decimal, electricity_reference: Decimal
) -> tuple[Decimal | None, Decimal | None]:
    """Return the coefficients in saving (%) = 100 - coefficient * fuel emissions."""
    installation = getattr(entity, "energy_installation", None)
    if installation is None:
        return None, None

    production_type = installation.production_type
    thermal_efficiency = _efficiency(installation.thermal_efficiency)
    electrical_efficiency = _efficiency(installation.electrical_efficiency)

    if production_type == EnergyInstallation.HEAT and thermal_efficiency is not None:
        return 100 / (thermal_efficiency * heat_reference), None

    if production_type == EnergyInstallation.ELECTRICITY and electrical_efficiency is not None:
        return None, 100 / (electrical_efficiency * electricity_reference)

    if production_type == EnergyInstallation.COGENERATION:
        if thermal_efficiency is None or electrical_efficiency is None or installation.useful_temperature is None:
            return None, None
        temperature = Decimal(str(installation.useful_temperature))
        if not temperature.is_finite() or temperature <= 0:
            return None, None
        # B.1.d: T0 = 273.15 K; useful_temperature is stored in degrees Celsius.
        carnot = temperature / (temperature + Decimal("273.15"))
        denominator = electrical_efficiency + carnot * thermal_efficiency
        return (
            100 * carnot / (denominator * heat_reference),
            100 / (denominator * electricity_reference),
        )

    return None, None


def annotate_ghg_reduction(
    queryset: QuerySet[Action],
    entity: Entity,
    *,
    heat_reference: Decimal = Decimal("80"),
    electricity_reference: Decimal = Decimal("183"),
) -> QuerySet[Action]:
    """Add ghg_reduction_heat and ghg_reduction_electricity percentages in SQL.

    The queryset stays unevaluated and keeps its rows, filters and ordering.
    Load the entity's installation at most once to prepare constant coefficients.
    Apply before ordering/filtering/pagination; annotations retain 12 decimals.
    Unused outputs or incomplete installation parameters produce SQL NULL.
    Only root solid biomass lots held by entity receive a result; other rows
    are preserved with NULL reductions. Emission annotations are not required.
    Exceptional comparators (124 for proven direct coal replacement; 212 for
    electricity in outermost regions) must be selected explicitly by the caller.
    """
    if heat_reference not in (80, 124) or electricity_reference not in (183, 212):
        raise ValueError("RED fossil comparators must be 80/124 for heat and 183/212 for electricity.")

    heat_coefficient, electricity_coefficient = _reduction_coefficients(
        entity, Decimal(str(heat_reference)), Decimal(str(electricity_reference))
    )
    output_field = DecimalField(max_digits=32, decimal_places=12)
    # Annex VI B.1.a. Action.ei belongs to hydrogen, not biomass.
    emissions = F("eec") + F("el") + F("ep") + F("etd") + F("eu") - F("esca") - F("eccs") - F("eccr")

    def reduction(coefficient: Decimal | None):
        if coefficient is None:
            return Value(None, output_field=output_field)
        return Case(
            When(
                industry=Industry.SOLID_BIOMASS,
                holder_id=entity.pk,
                parent__isnull=True,
                then=Cast(Value(Decimal("100")) - emissions * Value(coefficient), output_field=output_field),
            ),
            default=Value(None, output_field=output_field),
            output_field=output_field,
        )

    return queryset.annotate(
        ghg_reduction_heat=reduction(heat_coefficient),
        ghg_reduction_electricity=reduction(electricity_coefficient),
    )

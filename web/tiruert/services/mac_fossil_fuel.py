from __future__ import annotations

import math

from django.db.models import Case, F, FloatField, QuerySet, Sum, When
from rest_framework.exceptions import ValidationError

from tiruert.models import MacFossilFuel


def validate_density(density: float) -> None:
    try:
        valid = math.isfinite(density) and density > 0
    except (TypeError, ValueError, OverflowError):
        valid = False
    if not valid:
        raise ValidationError({"masse_volumique": "A finite, strictly positive density is required for kg MACs."})


def volume_in_litres(queryset: QuerySet[MacFossilFuel]) -> Case:
    for density in (
        queryset.filter(unit=MacFossilFuel.KG).order_by().values_list("fuel__masse_volumique", flat=True).distinct()
    ):
        validate_density(density)
    return Case(
        When(unit=MacFossilFuel.KG, then=F("volume") / F("fuel__masse_volumique")),
        default=F("volume"),
        output_field=FloatField(),
    )


def aggregate_macs(queryset: QuerySet[MacFossilFuel]) -> QuerySet[MacFossilFuel, dict[str, int | float | str | None]]:
    volume = volume_in_litres(queryset)
    return (
        queryset.order_by()
        .values("operator_id", "year", "period", "fuel_id", "fuel__nomenclature")
        .annotate(total_volume=Sum(volume))
        .order_by("year", "period", "fuel__nomenclature", "fuel_id")
    )

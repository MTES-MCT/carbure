from decimal import Decimal

from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import ValidationError

from traceability.models import Material

EMISSION_FIELDS = ("eec", "el", "ep", "etd", "eu", "esca", "eccs", "eccr")


def get_default_emissions(
    material: Material, shipping_distance_min: int, shipping_distance_max: int | None
) -> dict[str, Decimal]:
    """Return emissions for the exact distance range, with all other emission fields set to zero."""
    red_material = material.red_material
    defaults = list(red_material.ghg_defaults.all()) if red_material else []

    if not defaults:
        raise ValidationError(
            {"material": _("Aucune valeur d'émission de GES par défaut n'est disponible pour ce combustible.")}
        )

    matching_defaults = [
        default
        for default in defaults
        if default.distance_min == shipping_distance_min and default.distance_max == shipping_distance_max
    ]

    if not matching_defaults:
        raise ValidationError(
            {"shipping_distance": _("Aucune valeur d'émission de GES par défaut ne couvre la distance parcourue.")}
        )

    if len(matching_defaults) > 1:
        raise ValidationError(
            {"shipping_distance": _("Plusieurs valeurs d'émission de GES par défaut couvrent la distance parcourue.")}
        )

    default = matching_defaults[0]
    emissions = dict.fromkeys((*EMISSION_FIELDS, "ei"), Decimal("0"))
    emissions.update({field: getattr(default, field) for field in ("eec", "ep", "etd", "eu")})

    return emissions

from datetime import date
from decimal import Decimal
from functools import partial

from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from core.excel import ExcelColor
from core.serializer_fields import LabelChoiceField
from core.serializers import check_fields_required
from solid_biomass.serializers.ghg_default_reference import GhgDefaultReferenceSerializer
from solid_biomass.serializers.material_reference import MaterialReferenceSerializer
from solid_biomass.services.emissions import EMISSION_FIELDS, get_default_emissions
from traceability.models import Action, ActionStatus
from traceability.serializers.excel import (
    ActionExcelImportSerializer,
    DeliveryYearField,
    EmissionField,
    MaterialField,
    QuantityField,
)
from traceability.serializers.fields import LookupSlugRelatedField, ShippingDistanceRangeField

SBMaterialField = partial(
    MaterialField,
    label="Combustible",
    help_text="Référentiel",
    style={"background": ExcelColor.GREEN},
)

DeliveredQuantityField = partial(
    QuantityField,
    label="Quantité livrée (tonnes)",
    help_text="Cumulé sur une année pour une durabilité équivalente par combustible",
    decimal_places=6,
    min_value=Decimal("0.000001"),
)

SupplyCountryField = partial(
    LookupSlugRelatedField,
    lookup="supply_country",
    slug_field="name",
    label="Pays d'approvisionnement",
    help_text="Liste des pays à choisir",
    style={"background": ExcelColor.ORANGE},
    error_messages={"does_not_exist": _("Pays inconnu")},
)

TravelledDistanceField = partial(
    ShippingDistanceRangeField,
    allowed_ranges=[(1, 500), (500, 2500), (2500, 10000), (10000, None)],
    source="*",
    style={"background": ExcelColor.ORANGE},
    label="Distance parcourue (km)",
    help_text="Liste de choix",
)

SBEmissionField = partial(
    EmissionField,
    required=False,
    allow_null=True,
)

UseDefaultEmissionsField = partial(
    LabelChoiceField,
    choices=[(True, "Oui"), (False, "Non")],
    write_only=True,
    label="Utiliser les valeurs d'émission de GES",
    help_text="Oui / non",
    style={"background": ExcelColor.BLUE},
    error_messages={"invalid_choice": _("La valeur doit être Oui ou Non.")},
)


class SolidBiomassActionExcelImportSerializer(ActionExcelImportSerializer):
    material = SBMaterialField()
    quantity = DeliveredQuantityField()
    delivery_year = DeliveryYearField()
    supply_country = SupplyCountryField()
    shipping_distance = TravelledDistanceField()
    use_default_emissions = UseDefaultEmissionsField()

    eec = SBEmissionField(label="EEC")
    el = SBEmissionField(label="EL")
    ep = SBEmissionField(label="EP")
    etd = SBEmissionField(label="ETD", help_text="Transport et distribution")
    eu = SBEmissionField(label="EU")
    esca = SBEmissionField(label="ESCA")
    eccs = SBEmissionField(label="ECCS")
    eccr = SBEmissionField(label="ECCR")

    class Meta(ActionExcelImportSerializer.Meta):
        template_title = "Lots de biomasse solide"
        initial_status = ActionStatus.PENDING
        reference_sheets = [
            MaterialReferenceSerializer,
            GhgDefaultReferenceSerializer,
        ]
        fields = [
            "material",
            "quantity",
            "delivery_year",
            "supply_country",
            "shipping_distance",
            "use_default_emissions",
            "eec",
            "el",
            "ep",
            "etd",
            "eu",
            "esca",
            "eccs",
            "eccr",
        ]

    def check_emissions(self, attrs):
        if not attrs["use_default_emissions"]:
            check_fields_required(attrs, EMISSION_FIELDS)
            return

        errors = {}
        for field in EMISSION_FIELDS:
            if attrs.pop(field, None) is not None:
                errors[field] = _("Laissez cette colonne vide lorsque les valeurs d'émission de GES sont utilisées.")

        if errors:
            raise serializers.ValidationError(errors)

        attrs.update(
            get_default_emissions(
                attrs["material"],
                attrs["shipping_distance_min"],
                attrs["shipping_distance_max"],
            )
        )

    def validate(self, attrs):
        attrs = super().validate(attrs)
        self.check_emissions(attrs)

        attrs["quantity"] *= 1000
        attrs["working_date"] = date(attrs.pop("delivery_year"), 12, 31)
        attrs["type"] = Action.CONSUME
        return attrs

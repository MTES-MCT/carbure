from decimal import Decimal
from functools import partial

from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from core.excel import ExcelColor
from core.serializers import check_fields_required_when
from traceability.models import Action, ActionStatus
from traceability.serializers.excel import (
    ActionExcelImportSerializer,
    CertificateField,
    EmissionField,
    MaterialField,
    PosIdField,
    QuantityField,
    SiteField,
    WorkingDateField,
)

SHIPPING_FUEL_TYPES = (
    "Diesel B7",
    "B100",
    "HVO",
    "BioGNV",
    "GNV",
    "Électrique",
    "Hydrogène",
    "Non applicable",
)


H2PosIdField = partial(
    PosIdField,
    label="N° de PoS",
)

H2CertificateField = partial(
    CertificateField,
    label="N° du certificat du producteur",
)

H2MaterialField = partial(
    MaterialField,
    label="Nature d'H2",
)

H2SiteField = partial(
    SiteField,
    label="Station",
    help_text="Liste de choix - Nom de la station dans carbure",
)

H2WorkingDateField = partial(
    WorkingDateField,
    label="Mois d'utilisation / consommation",
)

H2QuantityField = partial(
    QuantityField,
    label="Quantité consommée (kg)",
    help_text="Peut être différent de la quantité du lot/batch — Chiffre strictement supérieur à 0",
)

LotIdField = partial(
    serializers.CharField,
    write_only=True,
    label="ID_LOT/Batch ID",
    style={"background": ExcelColor.BLUE},
    help_text="Peut être répété sur plusieurs lignes si le lot est fractionné entre plusieurs stations / mois",
)

LotQuantityField = partial(
    serializers.DecimalField,
    max_digits=13,
    decimal_places=3,
    min_value=Decimal("0"),
    write_only=True,
    label="Quantite (kg)",
    style={"background": ExcelColor.BLUE},
    help_text="Quantité TOTALE du lot, constante quelle que soit la ligne (ne pas re-décompter)",
)

ProducerField = partial(
    serializers.CharField,
    write_only=True,
    label="Producteur",
    style={"background": ExcelColor.BLUE},
    help_text="Raison sociale du producteur",
)

ConsumedOnProductionSiteField = partial(
    serializers.ChoiceField,
    choices=["Oui", "Non"],
    write_only=True,
    error_messages={"invalid_choice": _("La valeur doit être Oui ou Non.")},
    label="L'H2 est-il consommé sur le site de production",
    style={"background": ExcelColor.ORANGE},
    help_text="Si oui, passer directement à la section consommation — Oui/Non",
)

ShippingMassField = partial(
    serializers.DecimalField,
    max_digits=13,
    decimal_places=3,
    min_value=Decimal("0"),
    required=False,
    allow_null=True,
    write_only=True,
    label="Masse transportée (kg)",
    style={"background": ExcelColor.ORANGE},
    help_text="",
)

ShippingFuelTypeField = partial(
    serializers.ChoiceField,
    choices=SHIPPING_FUEL_TYPES,
    required=False,
    allow_null=True,
    allow_blank=True,
    write_only=True,
    error_messages={"invalid_choice": _("La valeur doit être l’une des options proposées.")},
    label="Type de carburant pour le transport",
    style={"background": ExcelColor.ORANGE},
    help_text="Obligatoire si l'H2 n'est pas consommé sur site et que le mode de transport est routier",
)

Etd1Field = partial(
    EmissionField,
    required=False,
    allow_null=True,
    write_only=True,
    label="Etd1 : émissions liées au transport du lot et à sa compression en vue de l'expédition (gCO2eq/MJ)",
    style={"background": ExcelColor.ORANGE},
)

Etd2Field = partial(
    EmissionField,
    write_only=True,
    label="Etd2 : émissions propres à l'activité de distribution, à ajouter à Etd1 (gCO2eq/MJ)",
    style={"background": ExcelColor.GREEN},
)

TRANSPORT_FIELDS = ("shipping_method", "shipping_distance_max", "shipping_date", "etd1")


def _not_consumed_on_production_site(attrs):
    return attrs.get("consumed_on_production_site") == "Non"


def _road_transport_off_site(attrs):
    return _not_consumed_on_production_site(attrs) and attrs.get("shipping_method") == Action.ROAD


class H2ActionExcelImportSerializer(ActionExcelImportSerializer):
    pos_id = H2PosIdField()
    certificate = H2CertificateField()
    material = H2MaterialField()
    site = H2SiteField()
    working_date = H2WorkingDateField()
    quantity = H2QuantityField()

    lot_id = LotIdField()
    lot_quantity = LotQuantityField()
    producer = ProducerField()
    consumed_on_production_site = ConsumedOnProductionSiteField()
    shipping_mass = ShippingMassField()
    shipping_fuel_type = ShippingFuelTypeField()
    etd1 = Etd1Field()
    etd2 = Etd2Field()

    class Meta(ActionExcelImportSerializer.Meta):
        template_title = "Lots H2"
        initial_status = ActionStatus.PENDING
        fields = [
            "lot_id",
            "pos_id",
            "lot_quantity",
            "producer",
            "certificate",
            "material",
            "ei",
            "ep",
            "consumed_on_production_site",
            "shipping_method",
            "shipping_distance_max",
            "shipping_mass",
            "shipping_fuel_type",
            "shipping_date",
            "etd1",
            "etd2",
            "site",
            "working_date",
            "quantity",
            "eu",
            "eccs",
        ]

    def validate(self, attrs):
        attrs = super().validate(attrs)
        check_fields_required_when(
            attrs,
            [
                (_not_consumed_on_production_site, TRANSPORT_FIELDS),
                (_road_transport_off_site, ("shipping_fuel_type",)),
            ],
        )
        etd1 = attrs.pop("etd1", None) or Decimal("0")
        attrs["etd"] = etd1 + attrs.pop("etd2")
        attrs["type"] = Action.CONSUME
        return attrs

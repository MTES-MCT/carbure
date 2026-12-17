from decimal import Decimal
from functools import partial

from django.utils.encoding import force_str
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from core.serializer_fields import LabelChoiceField
from traceability.models import Action
from traceability.serializers.fields import (
    EMISSION_DECIMAL,
    ExcelDateField,
    ExcelMonthYearField,
    LookupSlugRelatedField,
    TruncatingDecimalField,
)

# Shared section colors so each industry reuses the same palette.
EXCEL_PRODUCTION_COLOR = "#D9EAF7"
EXCEL_TRANSPORT_COLOR = "#FCE4D6"
EXCEL_CONSUMPTION_COLOR = "#E2F0D9"

ACTION_EXCEL_COLUMNS = {
    "pos_id": {
        "header": "N° de POS",
        "comment": "N° de la preuve de durabilité (max 48 caractères)",
        "color": EXCEL_PRODUCTION_COLOR,
    },
    "certificate": {
        "header": "N° de certificat",
        "comment": "Liste de choix",
        "options": lambda entity, handler: list(
            handler.lookups.certificate(entity).values_list("certificate_id", flat=True)
        ),
        "color": EXCEL_PRODUCTION_COLOR,
    },
    "material": {
        "header": "Matière",
        "comment": "Liste de choix",
        "options": lambda entity, handler: list(handler.lookups.material(entity).values_list("name", flat=True)),
        "color": EXCEL_PRODUCTION_COLOR,
    },
    "quantity": {
        "header": "Quantité",
        "comment": "Chiffre strictement supérieur à 0",
        "color": EXCEL_CONSUMPTION_COLOR,
    },
    "site": {
        "header": "Site",
        "comment": "Liste de choix",
        "options": lambda entity, handler: list(handler.lookups.site(entity).values_list("name", flat=True)),
        "color": EXCEL_CONSUMPTION_COLOR,
    },
    "shipping_date": {
        "header": "Date d'expédition",
        "comment": "Format : JJ/MM/AAAA",
        "color": EXCEL_TRANSPORT_COLOR,
    },
    "shipping_distance": {
        "header": "Distance de livraison (km)",
        "comment": "Chiffre supérieur ou égal à 0",
        "color": EXCEL_TRANSPORT_COLOR,
    },
    "shipping_method": {
        "header": "Mode de transport",
        "comment": "Liste de choix",
        "options": [force_str(label) for _, label in Action.SHIPPING_METHODS],
        "color": EXCEL_TRANSPORT_COLOR,
    },
    "eec": {
        "header": "EEC",
        "comment": "Émissions résultant de l'extraction ou de la culture des matières premières - Chiffre supérieur ou égal à 0",  # noqa: E501
        "color": EXCEL_PRODUCTION_COLOR,
    },
    "el": {
        "header": "EL",
        "comment": "Émissions annualisées résultant de modifications des stocks de carbone dues à des changements dans l'affectation des sols - Chiffre supérieur ou égal à 0",  # noqa: E501
        "color": EXCEL_PRODUCTION_COLOR,
    },
    "ei": {
        "header": "EI",
        "comment": "Emissions liées aux intrants (gCO2eq/MJ de carburant) - Chiffre supérieur ou égal à 0",  # noqa: E501
        "color": EXCEL_PRODUCTION_COLOR,
    },
    "ep": {
        "header": "EP",
        "comment": "Emissions liées à la production (gCO2eq/MJ de carburant) - Chiffre supérieur ou égal à 0",  # noqa: E501
        "color": EXCEL_PRODUCTION_COLOR,
    },
    "etd": {
        "header": "ETD",
        "comment": "Emissions liées au transport et à la distribution (gCO2eq/MJ de carburant) - Chiffre supérieur ou égal à 0",  # noqa: E501
        "color": EXCEL_TRANSPORT_COLOR,
    },
    "eu": {
        "header": "EU",
        "comment": "Émissions résultant du carburant à l'usage (gCO2eq/MJ de carburant) - Chiffre supérieur ou égal à 0",  # noqa: E501
        "color": EXCEL_CONSUMPTION_COLOR,
    },
    "eccs": {
        "header": "ECCS",
        "comment": "Réductions d'émissions dues au captage et au stockage géologique du carbone (gCO₂éq/MJ de carburant) - Chiffre supérieur ou égal à 0",  # noqa: E501
        "color": EXCEL_CONSUMPTION_COLOR,
    },
    "esca": {
        "header": "ESCA",
        "comment": "Réductions d'émissions dues à l'accumulation du carbone dans les sols grâce à une meilleure gestion agricole - Chiffre supérieur ou égal à 0",  # noqa: E501
        "color": EXCEL_PRODUCTION_COLOR,
    },
    "eccr": {
        "header": "ECCR",
        "comment": "Réductions d'émissions dues au piégeage et à la substitution du CO2 - Chiffre supérieur ou égal à 0",  # noqa: E501
        "color": EXCEL_CONSUMPTION_COLOR,
    },
    "working_date": {
        "header": "Date de consommation",
        "comment": "Format : MM/AAAA",
        "color": EXCEL_CONSUMPTION_COLOR,
    },
}


def excel_column(key: str, **overrides) -> dict:
    return {"key": key, **ACTION_EXCEL_COLUMNS[key], **overrides}


MaterialField = partial(
    LookupSlugRelatedField,
    lookup="material",
    slug_field="name",
    label="Matière",
    help_text="Liste de choix",
    style={"color": "#D9EAF7"},
    error_messages={"does_not_exist": _("Matière inconnue")},
)

CertificateField = partial(
    LookupSlugRelatedField,
    lookup="certificate",
    slug_field="certificate_id",
    label="N° de certificat",
    help_text="Liste de choix",
    style={"color": "#D9EAF7"},
    error_messages={"does_not_exist": _("Certificat inconnu")},
)

SiteField = partial(
    LookupSlugRelatedField,
    lookup="site",
    slug_field="name",
    label="Site",
    help_text="Liste de choix",
    style={"color": "#E2F0D9"},
    error_messages={"does_not_exist": _("Site inconnu")},
)

QuantityField = partial(
    TruncatingDecimalField,
    max_digits=13,
    decimal_places=3,
    min_value=Decimal("0.001"),
    label="Quantité",
    help_text="Chiffre strictement supérieur à 0",
    style={"color": "#E2F0D9"},
    error_messages={"min_value": _("La quantité doit être strictement positive.")},
)

DeliveryYearField = partial(
    serializers.IntegerField,
    label="Année de livraison",
    min_value=1900,
    max_value=9999,
    style={"color": "#FCE4D6"},
)

EmissionField = partial(
    TruncatingDecimalField,
    **EMISSION_DECIMAL,
    min_value=Decimal("0"),
    help_text="gCO₂eq/MJ, valeur supérieure ou égale à 0.",
    style={"color": "#D9EAF7"},
)

PosIdField = partial(
    serializers.CharField,
    max_length=48,
    label="N° de POS",
    help_text="N° de la preuve de durabilité (max 48 caractères)",
    style={"color": "#D9EAF7"},
)

WorkingDateField = partial(
    ExcelMonthYearField,
    input_formats=["%m/%Y"],
    label="Date de consommation",
    error_messages={"invalid": _("La période doit être au format mois/année.")},
    help_text="Format : MM/AAAA",
    style={"color": "#E2F0D9"},
)


ShippingDateField = partial(
    ExcelDateField,
    input_formats=["%d/%m/%Y"],
    allow_null=True,
    error_messages={"invalid": _("La date doit être au format jour/mois/année.")},
    label="Date d'expédition",
    help_text="Format : JJ/MM/AAAA",
    style={"color": "#FCE4D6"},
)

ShippingDistanceField = partial(
    serializers.IntegerField,
    min_value=0,
    required=False,
    allow_null=True,
    label="Distance de livraison (km)",
    help_text="Chiffre supérieur ou égal à 0",
    style={"color": "#FCE4D6"},
)

ShippingMethodField = partial(
    LabelChoiceField,
    choices=Action.SHIPPING_METHODS,
    required=False,
    allow_blank=True,
    label="Mode de transport",
    help_text="Liste de choix",
    style={"color": "#FCE4D6"},
)

EecField = partial(
    EmissionField,
    required=False,
    label="EEC",
    help_text="Émissions résultant de l'extraction ou de la culture des matières premières - Chiffre supérieur "
    "ou égal à 0",
)

ElField = partial(
    EmissionField,
    required=False,
    label="EL",
    help_text="Émissions annualisées résultant de modifications des stocks de carbone dues à des changements "
    "dans l'affectation des sols - Chiffre supérieur ou égal à 0",
)

EiField = partial(
    EmissionField,
    required=False,
    label="EI",
    help_text="Emissions liées aux intrants (gCO2eq/MJ de carburant) - Chiffre supérieur ou égal à 0",
)

EpField = partial(
    EmissionField,
    required=False,
    label="EP",
    help_text="Emissions liées à la production (gCO2eq/MJ de carburant) - Chiffre supérieur ou égal à 0",
)

EtdField = partial(
    EmissionField,
    required=False,
    label="ETD",
    help_text="Emissions liées au transport et à la distribution (gCO2eq/MJ de carburant) - Chiffre supérieur "
    "ou égal à 0",
    style={"color": "#FCE4D6"},
)

EuField = partial(
    EmissionField,
    required=False,
    label="EU",
    help_text="Émissions résultant du carburant à l'usage (gCO2eq/MJ de carburant) - Chiffre supérieur ou égal à 0",
    style={"color": "#E2F0D9"},
)

EccsField = partial(
    EmissionField,
    required=False,
    label="ECCS",
    help_text="Réductions d'émissions dues au captage et au stockage géologique du carbone (gCO₂éq/MJ de "
    "carburant) - Chiffre supérieur ou égal à 0",
    style={"color": "#E2F0D9"},
)

EscaField = partial(
    EmissionField,
    required=False,
    label="ESCA",
    help_text="Réductions d'émissions dues à l'accumulation du carbone dans les sols grâce à une meilleure "
    "gestion agricole - Chiffre supérieur ou égal à 0",
)

EccrField = partial(
    EmissionField,
    required=False,
    label="ECCR",
    help_text="Réductions d'émissions dues au piégeage et à la substitution du CO2 - Chiffre supérieur ou égal à 0",
    style={"color": "#E2F0D9"},
)

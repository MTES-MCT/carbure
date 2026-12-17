from decimal import Decimal
from functools import partial

from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from core.serializer_fields import LabelChoiceField
from core.serializer_validators import UniqueInListSerializer
from traceability.models import Action
from traceability.serializers.fields import (
    EMISSION_DECIMAL,
    ExcelDateField,
    ExcelMonthYearField,
    LookupSlugRelatedField,
    TruncatingDecimalField,
)
from traceability.services.action_import_file import store_action_import_file
from traceability.services.excel_parser import parse_file
from traceability.services.excel_template import build_template_columns, generate_template, get_data_start_row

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

ACTION_MODEL_FIELDS = {field.name for field in Action._meta.fields}


class ActionExcelImportSerializer(serializers.ModelSerializer):
    pos_id = PosIdField()
    material = MaterialField()
    certificate = CertificateField()
    quantity = QuantityField()
    site = SiteField()
    shipping_date = ShippingDateField()
    shipping_distance = ShippingDistanceField()
    shipping_method = ShippingMethodField()
    working_date = WorkingDateField()
    eec = EecField()
    el = ElField()
    ei = EiField()
    ep = EpField()
    etd = EtdField()
    eu = EuField()
    eccs = EccsField()
    esca = EscaField()
    eccr = EccrField()

    @property
    def excel_fields(self):
        return {name: field for name, field in self.fields.items() if not field.read_only}

    @property
    def data_start_row(self):
        return get_data_start_row(build_template_columns(self.excel_fields))

    def generate_template(self):
        return generate_template(self.excel_fields, getattr(self.Meta, "template_title", "Import"))

    def parse(self, file):
        return parse_file(file, self.excel_fields, getattr(self.Meta, "template_title", "Import"))


class ActionExcelImportListSerializer(UniqueInListSerializer):
    """Persist validated rows using the initial status declared in the child serializer Meta."""

    unique_fields = ["pos_id"]

    def create(self, validated_data):
        holder = self.context["entity"]
        industry = self.context["handler"].industry
        initial_status = self.child.Meta.initial_status

        stored_file = store_action_import_file(
            self.context["import_file"],
            entity=holder,
            user=self.context["request"].user,
        )

        try:
            actions = [
                Action(
                    **{key: value for key, value in row.items() if key in ACTION_MODEL_FIELDS},
                    file=stored_file,
                    holder=holder,
                    industry=industry,
                )
                for row in validated_data
            ]
            return Action.bulk_create(actions, default_status=initial_status)
        except Exception:
            stored_file.url.delete(save=False)
            raise

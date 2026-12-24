from decimal import Decimal
from functools import partial

from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from core.excel import ExcelColor
from core.import_export_template import get_data_start_row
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
from traceability.services.action_excel_import import create_actions_from_excel
from traceability.services.excel_template import build_template_columns

MaterialField = partial(
    LookupSlugRelatedField,
    lookup="material",
    slug_field="name",
    label="Matière",
    help_text="Liste de choix",
    style={"background": ExcelColor.BLUE},
    error_messages={"does_not_exist": _("Matière inconnue")},
)

CertificateField = partial(
    LookupSlugRelatedField,
    lookup="certificate",
    slug_field="certificate_id",
    label="N° de certificat",
    help_text="Liste de choix",
    style={"background": ExcelColor.BLUE},
    error_messages={"does_not_exist": _("Certificat inconnu")},
)

SiteField = partial(
    LookupSlugRelatedField,
    lookup="site",
    slug_field="name",
    label="Site",
    help_text="Liste de choix",
    style={"background": ExcelColor.GREEN},
    error_messages={"does_not_exist": _("Site inconnu")},
)

QuantityField = partial(
    TruncatingDecimalField,
    max_digits=13,
    decimal_places=3,
    min_value=Decimal("0.001"),
    label="Quantité",
    help_text="Chiffre strictement supérieur à 0",
    style={"background": ExcelColor.GREEN},
    error_messages={"min_value": _("La quantité doit être strictement positive.")},
)

DeliveryYearField = partial(
    serializers.IntegerField,
    label="Année de livraison",
    min_value=1900,
    max_value=9999,
    style={"background": ExcelColor.ORANGE},
)

EmissionField = partial(
    TruncatingDecimalField,
    **EMISSION_DECIMAL,
    min_value=Decimal("0"),
    help_text="gCO₂eq/MJ, valeur supérieure ou égale à 0.",
    style={"background": ExcelColor.BLUE},
)

PosIdField = partial(
    serializers.CharField,
    max_length=48,
    label="N° de POS",
    help_text="N° de la preuve de durabilité (max 48 caractères)",
    style={"background": ExcelColor.BLUE},
)

WorkingDateField = partial(
    ExcelMonthYearField,
    input_formats=["%m/%Y"],
    label="Date de consommation",
    error_messages={"invalid": _("La période doit être au format mois/année.")},
    help_text="Format : MM/AAAA",
    style={"background": ExcelColor.GREEN},
)


ShippingDateField = partial(
    ExcelDateField,
    input_formats=["%d/%m/%Y"],
    allow_null=True,
    error_messages={"invalid": _("La date doit être au format jour/mois/année.")},
    label="Date d'expédition",
    help_text="Format : JJ/MM/AAAA",
    style={"background": ExcelColor.ORANGE},
)

ShippingDistanceField = partial(
    serializers.IntegerField,
    min_value=0,
    required=False,
    allow_null=True,
    label="Distance de livraison (km)",
    help_text="Chiffre supérieur ou égal à 0",
    style={"background": ExcelColor.ORANGE},
)

ShippingMethodField = partial(
    LabelChoiceField,
    choices=Action.SHIPPING_METHODS,
    required=False,
    allow_blank=True,
    label="Mode de transport",
    help_text="Liste de choix",
    style={"background": ExcelColor.ORANGE},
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
    style={"background": ExcelColor.ORANGE},
)

EuField = partial(
    EmissionField,
    required=False,
    label="EU",
    help_text="Émissions résultant du carburant à l'usage (gCO2eq/MJ de carburant) - Chiffre supérieur ou égal à 0",
    style={"background": ExcelColor.GREEN},
)

EccsField = partial(
    EmissionField,
    required=False,
    label="ECCS",
    help_text="Réductions d'émissions dues au captage et au stockage géologique du carbone (gCO₂éq/MJ de "
    "carburant) - Chiffre supérieur ou égal à 0",
    style={"background": ExcelColor.GREEN},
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
    style={"background": ExcelColor.GREEN},
)


class ActionExcelImportListSerializer(UniqueInListSerializer):
    unique_fields = ["pos_id"]

    def create(self, validated_data):
        return create_actions_from_excel(
            validated_data,
            uploaded_file=self.context["import_file"],
            entity=self.context["entity"],
            user=self.context["request"].user,
            industry=self.context["handler"].industry,
            initial_status=self.child.Meta.initial_status,
        )


class ActionExcelImportSerializer(serializers.ModelSerializer):
    pos_id = PosIdField()
    material = MaterialField()
    certificate = CertificateField()
    quantity = QuantityField()
    site = SiteField()
    shipping_date = ShippingDateField()
    shipping_distance_max = ShippingDistanceField()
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

    class Meta:
        model = Action
        template_title = "Actions"
        list_serializer_class = ActionExcelImportListSerializer
        reference_sheets = []

    @property
    def template_title(self):
        return getattr(self.Meta, "template_title", "Import")

    @property
    def excel_fields(self):
        return {name: field for name, field in self.fields.items() if not field.read_only}

    @property
    def data_start_row(self):
        return get_data_start_row(build_template_columns(self.excel_fields))

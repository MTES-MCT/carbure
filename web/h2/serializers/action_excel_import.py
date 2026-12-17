from decimal import Decimal

from core.serializers import check_fields_required_when
from h2.handlers.excel import (
    ConsumedOnProductionSiteField,
    Etd1Field,
    Etd2Field,
    H2CertificateField,
    H2MaterialField,
    H2PosIdField,
    H2QuantityField,
    H2SiteField,
    H2WorkingDateField,
    LotIdField,
    LotQuantityField,
    ProducerField,
    ShippingFuelTypeField,
    ShippingMassField,
)
from traceability.handlers.excel import (
    EccsField,
    EiField,
    EpField,
    EuField,
    ShippingDateField,
    ShippingDistanceField,
    ShippingMethodField,
)
from traceability.models import Action, ActionStatus
from traceability.serializers.excel import ActionExcelImportListSerializer, ActionExcelModelSerializer

TRANSPORT_FIELDS = ("shipping_method", "shipping_distance", "shipping_date", "etd1")


def _not_consumed_on_production_site(attrs):
    return attrs.get("consumed_on_production_site") == "Non"


def _road_transport_off_site(attrs):
    return _not_consumed_on_production_site(attrs) and attrs.get("shipping_method") == Action.ROAD


class H2ActionExcelImportSerializer(ActionExcelModelSerializer):
    """H2 Excel extras: validated then discarded, not stored on Action."""

    ei = EiField()
    ep = EpField()
    eu = EuField()
    eccs = EccsField()
    shipping_date = ShippingDateField()
    shipping_distance = ShippingDistanceField()
    shipping_method = ShippingMethodField()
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

    class Meta:
        model = Action
        template_title = "Import actions H2"
        initial_status = ActionStatus.PENDING
        list_serializer_class = ActionExcelImportListSerializer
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
            "shipping_distance",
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

from datetime import date
from decimal import Decimal
from io import BytesIO

from openpyxl import load_workbook

from traceability.handlers.action import ActionIndustryHandler
from traceability.handlers.excel import (
    CertificateField,
    EccrField,
    EccsField,
    EecField,
    EiField,
    ElField,
    EpField,
    EscaField,
    EtdField,
    EuField,
    MaterialField,
    PosIdField,
    QuantityField,
    ShippingDateField,
    ShippingDistanceField,
    ShippingMethodField,
    SiteField,
    WorkingDateField,
)
from traceability.models import Action, ActionStatus, Industry
from traceability.serializers.excel import ActionExcelImportListSerializer, ActionExcelModelSerializer


class GenericActionImportSerializer(ActionExcelModelSerializer):
    """Exercise the shared fields independently of a production industry schema."""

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

    def validate(self, attrs):
        attrs = super().validate(attrs)
        attrs["type"] = Action.CONSUME
        return attrs

    class Meta:
        model = Action
        template_title = "Import actions H2"
        initial_status = ActionStatus.PENDING
        list_serializer_class = ActionExcelImportListSerializer
        fields = [
            "pos_id",
            "material",
            "certificate",
            "quantity",
            "site",
            "shipping_date",
            "shipping_distance",
            "shipping_method",
            "eec",
            "el",
            "ei",
            "ep",
            "etd",
            "eu",
            "eccs",
            "esca",
            "eccr",
            "working_date",
        ]


class GenericExcelHandler(ActionIndustryHandler):
    industry = Industry.H2
    excel_import_serializer_class = GenericActionImportSerializer


GENERIC_ROW = {
    "pos_id": "ACT-001",
    "material": "Matière",
    "certificate": "CERT-001",
    "quantity": Decimal("120000.000"),
    "site": "Site",
    "shipping_date": date(2026, 1, 15),
    "shipping_distance": 25,
    "shipping_method": "Transport routier",
    "working_date": date(2026, 2, 1),
    "eec": 0,
    "el": 0,
    "ei": 0,
    "ep": 0,
    "etd": 0,
    "eu": 0,
    "eccs": 0,
    "esca": 0,
    "eccr": 0,
}


def fill_action_template(handler, values_by_key, extra_headers=None):
    file_handle = handler.generate_import_template()
    workbook = load_workbook(filename=BytesIO(file_handle.read()))
    file_handle.close()
    sheet = workbook[f"Import actions {handler.industry}"]
    serializer = handler.excel_import_serializer_class(context={"handler": handler})
    data_row = serializer.data_start_row
    for column, key in enumerate(serializer.excel_fields, start=1):
        sheet.cell(row=data_row, column=column, value=values_by_key.get(key))
    if extra_headers:
        start = len(serializer.excel_fields) + 1
        for offset, (header, value) in enumerate(extra_headers):
            sheet.cell(row=1, column=start + offset, value=header)
            sheet.cell(row=data_row, column=start + offset, value=value)

    buffer = BytesIO()
    workbook.save(buffer)
    workbook.close()
    buffer.seek(0)
    return buffer


def filled_generic_template(*, material_name, site_name, certificate_id="", extra_headers=None, **overrides):
    return fill_action_template(
        GenericExcelHandler(),
        {
            **GENERIC_ROW,
            "material": material_name,
            "site": site_name,
            "certificate": certificate_id,
            **overrides,
        },
        extra_headers=extra_headers,
    )

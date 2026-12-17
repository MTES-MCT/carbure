from rest_framework import serializers

from core.serializer_validators import UniqueInListSerializer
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
from traceability.models import Action
from traceability.services.action_import_file import store_action_import_file
from traceability.services.excel_parser import parse_file
from traceability.services.excel_template import build_template_columns, generate_template, get_data_start_row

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

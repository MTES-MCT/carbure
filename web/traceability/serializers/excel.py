from rest_framework import serializers

from traceability.services.excel_parser import parse_file
from traceability.services.excel_template import build_template_columns, generate_template, get_data_start_row


class ActionExcelModelSerializer(serializers.ModelSerializer):
    """Use DRF fields as the definition of an Excel import.

    The traceability services handle workbook generation and parsing.
    Conversion, validation and creation follow the normal DRF lifecycle.
    """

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

"""Render traceability import templates from serializer field metadata."""

from django.utils.encoding import force_str
from rest_framework import serializers

from core.excel_template import build_serialized_sheet, build_template_columns, create_import_template
from core.serializer_fields import LabelChoiceField


def get_field_options(field):
    if isinstance(field, LabelChoiceField):
        return [force_str(label) for label in field.choices.values()]
    if isinstance(field, serializers.ChoiceField):
        return [force_str(value) for value in field.choices]
    if isinstance(field, serializers.SlugRelatedField):
        return [getattr(instance, field.slug_field) for instance in field.get_queryset()]
    return []


def generate_template(fields, title, reference_sheets=(), context=None):
    columns = build_template_columns(fields)
    for column, field in zip(columns, fields.values()):
        column["options"] = get_field_options(field)

    sheets = []
    for serializer_class in reference_sheets:
        serializer = serializer_class(serializer_class.Meta.source.all(), many=True, context=context)
        sheets.append(build_serialized_sheet(serializer_class.Meta.sheet_title, serializer))
    return create_import_template(title, columns, indent=1, data_row_height=18, valign="vcenter", reference_sheets=sheets)

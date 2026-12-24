"""Render traceability import templates from serializer field metadata."""

from django.utils.encoding import force_str
from rest_framework import serializers

from core.import_export_template import create_import_template
from core.serializer_fields import LabelChoiceField


def build_template_columns(fields):
    columns = []
    headers = set()
    for name, field in fields.items():
        header = force_str(field.label or name)
        if header in headers:
            raise ValueError("Excel field labels must be unique.")
        headers.add(header)
        columns.append(
            {
                "header": header,
                "comment": force_str(field.help_text or ""),
                "background": field.style.get("background"),
            }
        )
    return columns


def get_field_options(field):
    if isinstance(field, LabelChoiceField):
        return [force_str(label) for label in field.choices.values()]
    if isinstance(field, serializers.ChoiceField):
        return [force_str(value) for value in field.choices]
    if isinstance(field, serializers.SlugRelatedField):
        return [getattr(instance, field.slug_field) for instance in field.get_queryset()]
    return []


def generate_template(fields, title):
    columns = build_template_columns(fields)
    for column, field in zip(columns, fields.values()):
        column["options"] = get_field_options(field)
    return create_import_template(title, columns, indent=1, data_row_height=18, valign="vcenter")

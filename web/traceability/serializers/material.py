from rest_framework import serializers

from traceability.models import Material


class MaterialSerializer(serializers.ModelSerializer):
    category = serializers.CharField(source="classification.category", read_only=True, allow_null=True, default=None)

    class Meta:
        model = Material
        fields = ["id", "code", "name", "description", "category", "lhv", "density", "unit"]

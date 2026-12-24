from rest_framework import serializers

from traceability.models import Material
from traceability.models.action import Industry
from traceability.models.material_tag import T, Tag


class MaterialReferenceSerializer(serializers.ModelSerializer[Material]):
    name = serializers.CharField(label="Nom")
    category = serializers.CharField(source="classification.category", label="Catégorie", allow_null=True)
    description = serializers.CharField(label="Description")
    red_material = serializers.CharField(source="red_material.code", label="Référentiel RED", allow_null=True)
    is_waste_or_residue = serializers.BooleanField(label="Déchet ou résidu")

    class Meta:
        model = Material
        sheet_title = "Combustibles"
        fields = ["name", "category", "description", "red_material", "is_waste_or_residue"]

        source = (
            Material.objects.filter(T(Tag.INDUSTRY, Industry.SOLID_BIOMASS), is_active=True)
            .select_related("classification", "red_material")
            .order_by("name")
        )

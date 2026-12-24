from django.db.models import Exists, OuterRef
from rest_framework import serializers

from traceability.models import Material, MaterialGhgDefault
from traceability.models.action import Industry
from traceability.models.material_tag import T, Tag


class MaterialReferenceSerializer(serializers.ModelSerializer[Material]):
    name = serializers.CharField(label="Nom", style={"width": 50})
    ademe_code = serializers.CharField(label="Référentiel ADEME", allow_null=True, style={"width": 25})
    category = serializers.CharField(
        source="classification.category", label="Catégorie", allow_null=True, style={"width": 50}
    )
    red_material = serializers.CharField(
        source="red_material.code", label="Référentiel RED", allow_null=True, style={"width": 50}
    )
    description = serializers.CharField(label="Description", style={"width": 80})
    is_waste_or_residue = serializers.BooleanField(label="Déchet ou résidu")
    has_ghg_defaults = serializers.BooleanField(label="Valeur GES par défaut ?", read_only=True)

    class Meta:
        model = Material
        sheet_title = "Combustibles"
        fields = ["name", "category", "ademe_code", "red_material", "description", "is_waste_or_residue", "has_ghg_defaults"]

        source = (
            Material.objects.filter(T(Tag.INDUSTRY, Industry.SOLID_BIOMASS), is_active=True)
            .select_related("classification", "red_material")
            .order_by("name")
            .annotate(
                has_ghg_defaults=Exists(MaterialGhgDefault.objects.filter(red_material_id=OuterRef("red_material_id")))
            )
        )

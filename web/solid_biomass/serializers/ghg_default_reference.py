from functools import partial

from rest_framework import serializers

from traceability.models import MaterialGhgDefault

EmissionField = partial(
    serializers.DecimalField,
    max_digits=12,
    decimal_places=6,
    coerce_to_string=False,
    style={"width": 20},
)


class GhgDefaultReferenceSerializer(serializers.ModelSerializer[MaterialGhgDefault]):
    combustible = serializers.CharField(source="red_material.code", label="Combustible", style={"width": 90})
    distance = serializers.SerializerMethodField(label="Distance de transport")
    eec = EmissionField(label="eec (gCO₂eq/MJ)")
    ep = EmissionField(label="ep (gCO₂eq/MJ)")
    etd = EmissionField(label="etd (gCO₂eq/MJ)")
    eu = EmissionField(label="eu, hors CO₂ (gCO₂eq/MJ)")
    total = EmissionField(label="Total (gCO₂eq/MJ)")

    class Meta:
        model = MaterialGhgDefault
        sheet_title = "Valeurs GES par défaut"
        fields = ["combustible", "distance", "eec", "ep", "etd", "eu", "total"]
        source = MaterialGhgDefault.objects.select_related("red_material").order_by("red_material__code", "distance_min")

    def get_distance(self, obj):
        if obj.distance_max is None:
            return f"> {obj.distance_min} km"
        if obj.distance_min == obj.distance_max:
            return f"{obj.distance_min} km"
        return f"{obj.distance_min} - {obj.distance_max} km"

from django.db import models
from django.db.models import F, Q


class MaterialGhgDefault(models.Model):
    red_material = models.ForeignKey("traceability.RedMaterial", on_delete=models.PROTECT, related_name="ghg_defaults")
    distance_min = models.PositiveIntegerField(verbose_name="Distance minimale (km)")
    distance_max = models.PositiveIntegerField(verbose_name="Distance maximale (km)", null=True, blank=True)

    eec = models.DecimalField(max_digits=12, decimal_places=6, verbose_name="eec (gCO₂eq/MJ)")
    ep = models.DecimalField(max_digits=12, decimal_places=6, verbose_name="ep (gCO₂eq/MJ)")
    etd = models.DecimalField(max_digits=12, decimal_places=6, verbose_name="etd (gCO₂eq/MJ)")
    eu = models.DecimalField(max_digits=12, decimal_places=6, verbose_name="eu hors CO₂ (gCO₂eq/MJ)")
    total = models.DecimalField(max_digits=12, decimal_places=6, verbose_name="Total (gCO₂eq/MJ)")

    class Meta:
        db_table = "material_ghg_default"
        verbose_name = "Valeur GES par défaut d'une matière"
        verbose_name_plural = "Valeurs GES par défaut des matières"
        constraints = [
            models.CheckConstraint(
                condition=Q(distance_max__isnull=True) | Q(distance_max__gte=F("distance_min")),
                name="material_ghg_valid_distance_range",
            ),
            models.UniqueConstraint(fields=["red_material", "distance_min"], name="material_ghg_unique_distance_min"),
        ]

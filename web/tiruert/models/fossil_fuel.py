from django.db import models


class FossilFuelManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().select_related("fuel_category")


class FossilFuel(models.Model):
    USAGE_CHOICES = (
        ("ROUTIER", "Routier"),
        ("COMBUSTIBLE", "Combustible"),
        ("AGRICOLE", "Agricole"),
        ("AUTRE", "Autre"),
        ("AERIEN", "Aérien"),
        ("FERROVIAIRE", "Ferroviaire"),
        ("FLUVIAL", "Fluvial"),
        ("MARITIME", "Maritime"),
    )

    label = models.CharField(max_length=255)
    nomenclature = models.CharField(max_length=255)
    fuel_category = models.ForeignKey(
        "tiruert.FossilFuelCategory", null=True, on_delete=models.SET_NULL, related_name="fossil_fuels"
    )
    pci_litre = models.FloatField(default=0.0)
    masse_volumique = models.FloatField(default=0.0)
    pci_kg = models.FloatField(default=0.0)
    iricc_liable = models.BooleanField(default=False, verbose_name="Eligible IRICC")
    usage = models.CharField(max_length=20, choices=USAGE_CHOICES, blank=True, default="")

    objects = FossilFuelManager()

    def __str__(self):
        return self.label

    class Meta:
        db_table = "fossil_fuels"
        verbose_name = "Fossil Fuel"
        verbose_name_plural = "Fossil Fuels"

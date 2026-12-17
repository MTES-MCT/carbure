from django.db import models


class MacFossilFuelManager(models.Manager):
    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .select_related("fuel", "fuel__fuel_category", "operator", "depot")
            .only(
                "fuel_id",
                "operator_id",
                "unknown_siren",
                "volume",
                "unit",
                "period",
                "year",
                "depot_id",
                "start_date",
                "end_date",
                "fuel__label",
                "fuel__nomenclature",
                "fuel__fuel_category__name",
                "fuel__pci_litre",
                "fuel__masse_volumique",
                "operator__name",
                "depot__name",
            )
        )


class IriccMacFossilFuelManager(MacFossilFuelManager):
    def get_queryset(self):
        return super().get_queryset().filter(fuel__iricc_liable=True)


class MacFossilFuel(models.Model):
    L = "L"
    KG = "kg"
    UNIT_CHOICES = [(L, "L"), (KG, "kg")]

    fuel = models.ForeignKey("tiruert.FossilFuel", null=False, on_delete=models.CASCADE, related_name="mac")
    operator = models.ForeignKey(
        "core.Entity", null=True, blank=True, on_delete=models.CASCADE, related_name="fossil_fuel_mac"
    )
    unknown_siren = models.CharField(max_length=9, blank=True, default="")
    volume = models.FloatField(default=0.0)
    unit = models.CharField(max_length=3, choices=UNIT_CHOICES, default=L)
    period = models.IntegerField()
    year = models.IntegerField()
    depot = models.ForeignKey("transactions.Depot", null=True, on_delete=models.SET_NULL, related_name="fossil_fuel_mac")
    start_date = models.DateField()
    end_date = models.DateField()

    objects = IriccMacFossilFuelManager()
    all_objects = MacFossilFuelManager()

    def __str__(self):
        return f"{self.fuel} - {self.operator} - {self.volume} - {self.period} - {self.depot}"

    class Meta:
        db_table = "fossil_fuel_mac"
        verbose_name = "Fossil Fuel MAC"
        verbose_name_plural = "Fossil Fuels MACs"
        constraints = [
            models.UniqueConstraint(
                fields=["operator", "fuel", "period", "unit"],
                name="unique_mac_fossil_fuel_operator_fuel_period_unit",
            ),
        ]

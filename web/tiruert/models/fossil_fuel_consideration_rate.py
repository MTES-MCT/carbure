from django.db import models


class ConsiderationRateManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().select_related("fuel")


class FossilFuelConsiderationRate(models.Model):
    fuel = models.ForeignKey("tiruert.FossilFuel", on_delete=models.CASCADE, related_name="consideration_rates")
    consideration_rate = models.FloatField(blank=True, null=True, help_text="saisir 0,50 pour 50%")
    year = models.IntegerField()

    class Meta:
        db_table = "fossil_fuel_consideration_rates"
        verbose_name = "Consideration Rate for Fossil Fuel"
        verbose_name_plural = "Consideration Rates for Fossil Fuels"
        constraints = [
            models.UniqueConstraint(fields=["fuel", "year"], name="unique_fossil_fuel_rate_year"),
        ]

    objects = ConsiderationRateManager()

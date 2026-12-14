from django.contrib import admin

from solid_biomass.models import EnergyInstallation


@admin.register(EnergyInstallation)
class EnergyInstallationAdmin(admin.ModelAdmin):
    list_display = ["id", "name", "producer", "site_siret", "city", "production_type", "thermal_power"]
    list_filter = ["production_type", "heat_type", "icpe_regime", "is_enabled"]
    search_fields = ["name", "site_siret", "city", "producer__name", "producer__pk", "icpe_number"]
    list_select_related = ["producer", "created_by"]
    exclude = ["site_type"]

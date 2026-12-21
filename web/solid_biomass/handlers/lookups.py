from core.models import Pays
from traceability.handlers.lookups import certificate as certificate
from traceability.handlers.lookups import site as site
from traceability.models import Industry, Material, T, Tag


def material(_entity):
    return Material.objects.filter(T(Tag.INDUSTRY, Industry.SOLID_BIOMASS), is_active=True)


def supply_country(_entity):
    return Pays.objects.all().order_by("name")

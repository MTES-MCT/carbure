from core.models import GenericCertificate
from traceability.models import Material
from transactions.models import Site


def material(_entity):
    return Material.objects.filter(is_active=True)


def site(_entity):
    return Site.objects.all()


def certificate(_entity):
    return GenericCertificate.objects.all().order_by("certificate_id")

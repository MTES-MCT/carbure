from django.test import TestCase

from core.models.certificate import GenericCertificate
from entity.factories.entity import EntityFactory
from h2.factories.h2_station import H2StationFactory
from h2.handlers import lookups
from traceability.factories import MaterialFactory
from traceability.models import Industry, Tag
from transactions.factories.certificate import GenericCertificateFactory
from transactions.models import Site


class H2ActionLookupsTest(TestCase):
    fixtures = ["json/countries.json"]

    def test_materials_are_limited_to_hydrogen(self):
        hydrogen = MaterialFactory(
            code="HYDROGEN",
            name="Hydrogène gazeux",
            tags=[(Tag.INDUSTRY, Industry.H2), (Tag.INDUSTRY, Industry.SOLID_BIOMASS)],
        )
        wood = MaterialFactory(code="H2-WOOD", name="Bois", tags=[(Tag.INDUSTRY, Industry.SOLID_BIOMASS)])
        untagged = MaterialFactory(code="H2-UNTAGGED", name="Matière sans filière")
        inactive = MaterialFactory(code="H2-INACTIVE", is_active=False, tags=[(Tag.INDUSTRY, Industry.H2)])

        materials = list(lookups.material(None))

        self.assertIn(hydrogen, materials)
        self.assertNotIn(wood, materials)
        self.assertNotIn(untagged, materials)
        self.assertNotIn(inactive, materials)
        self.assertEqual(materials.count(hydrogen), 1)

    def test_sites_are_limited_to_entity_refueling_stations(self):
        entity = EntityFactory.create()
        station = H2StationFactory.create(created_by=entity)
        Site.objects.create(name="Dépôt Lyon", site_type=Site.EFS)

        self.assertEqual(list(lookups.site(entity).values_list("pk", flat=True)), [station.pk])

    def test_certificates_are_limited_to_certifhy(self):
        certifhy = GenericCertificateFactory.create(
            certificate_id="CHY-001",
            certificate_type=GenericCertificate.CERTIFHY,
        )
        iscc = GenericCertificateFactory.create(
            certificate_id="ISCC-001",
            certificate_type=GenericCertificate.ISCC,
        )

        results = list(lookups.certificate(None))

        self.assertIn(certifhy, results)
        self.assertTrue(all(c.certificate_type == GenericCertificate.CERTIFHY for c in results))
        self.assertNotIn(iscc, results)

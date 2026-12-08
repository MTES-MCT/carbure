import datetime

from django.test import TestCase
from django.urls import reverse

from core.models import Biocarburant, Entity, MatierePremiere, Pays
from core.tests_utils import setup_current_user
from tiruert.models import FossilFuel, FossilFuelCategory
from traceability.models import Material
from transactions.models import Depot, ProductionSite, Site


class ResourcesTest(TestCase):
    fixtures = [
        "json/countries.json",
        "json/entities.json",
    ]

    def setUp(self):
        self.admin = Entity.objects.filter(entity_type=Entity.ADMIN)[0]
        self.user = setup_current_user(self, "tester@carbure.local", "Tester", "gogogo", [(self.admin, "RW")], True)

    def test_get_mps(self):
        # create matieres premieres
        MatierePremiere.objects.update_or_create(name="MAT1", code="M1")
        MatierePremiere.objects.update_or_create(name="MAT2", code="M2")
        MatierePremiere.objects.update_or_create(name="MAT3", code="M3")
        MatierePremiere.objects.update_or_create(name="BLE", code="BLE")

        url = "resources-feedstocks"
        response = self.client.get(reverse(url))
        # api works
        assert response.status_code == 200
        # and returns 4 entries
        assert len(response.json()) >= 4
        # check if querying works
        response = self.client.get(reverse(url) + "?query=bl")
        assert response.status_code == 200
        # and returns filtered data
        data = response.json()
        assert len(data) == 1

    def test_get_feedstocks_is_methanogenic(self):
        # create matieres premieres with is_methanogenic flag
        MatierePremiere.objects.update_or_create(name="Lisier bovin", code="LISIER", defaults={"is_methanogenic": True})
        MatierePremiere.objects.update_or_create(name="Colza", code="COLZA", defaults={"is_methanogenic": False})
        MatierePremiere.objects.update_or_create(name="Fumier", code="FUMIER", defaults={"is_methanogenic": True})

        url = "resources-feedstocks"
        # test filtering by is_methanogenic=true
        response = self.client.get(reverse(url) + "?is_methanogenic=true")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2
        assert all(item["code"] in ["LISIER", "FUMIER"] for item in data)

        # test filtering by is_methanogenic=false
        response = self.client.get(reverse(url) + "?is_methanogenic=false")
        assert response.status_code == 200
        data = response.json()
        assert any(item["code"] == "COLZA" for item in data)

    def test_get_feedstocks_is_biofuel_feedstock(self):
        # create matieres premieres with is_biofuel_feedstock flag
        MatierePremiere.objects.update_or_create(name="Betterave", code="BETTERAVE", defaults={"is_biofuel_feedstock": True})
        MatierePremiere.objects.update_or_create(
            name="Dechets organiques", code="DECHETS", defaults={"is_biofuel_feedstock": False}
        )
        MatierePremiere.objects.update_or_create(name="Tournesol", code="TOURNESOL", defaults={"is_biofuel_feedstock": True})

        url = "resources-feedstocks"
        # test filtering by is_biofuel_feedstock=true
        response = self.client.get(reverse(url) + "?is_biofuel_feedstock=true")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2
        assert all(item["code"] in ["BETTERAVE", "TOURNESOL"] for item in data)

        # test filtering by is_biofuel_feedstock=false
        response = self.client.get(reverse(url) + "?is_biofuel_feedstock=false")
        assert response.status_code == 200
        data = response.json()
        assert any(item["code"] == "DECHETS" for item in data)

    def test_get_bcs(self):
        # create biocarburants
        Biocarburant.objects.update_or_create(name="BC1", code="BC1")
        Biocarburant.objects.update_or_create(name="BC2", code="BC2")
        Biocarburant.objects.update_or_create(name="BC3", code="BC3")
        Biocarburant.objects.update_or_create(name="Ethanol", code="ETH")

        url = "resources-biofuels"
        response = self.client.get(reverse(url))
        # api works
        assert response.status_code == 200
        # and returns 4 entries
        assert len(response.json()) >= 4
        # check if querying works
        response = self.client.get(reverse(url) + "?query=anol")
        assert response.status_code == 200
        # and returns filtered data
        data = response.json()

        assert len(data) == 1

    def test_get_bcs_with_biogpl(self):
        """Return displayed GPL biofuels only to producers with the Bio-GPL flag."""
        visible_gpl = Biocarburant.objects.create(name="Bio-GPL", code="BIOGPL", compatible_gpl=True)
        hidden_gpl = Biocarburant.objects.create(
            name="Bio-GPL hidden", code="BIOGPL_HIDDEN", is_displayed=False, compatible_gpl=True
        )
        producer = Entity.objects.create(name="Biofuel producer", entity_type=Entity.PRODUCER)
        url = reverse("resources-biofuels") + f"?entity_id={producer.id}"

        response = self.client.get(url)
        assert response.status_code == 200
        biofuels = response.json()
        assert visible_gpl.code not in [biofuel["code"] for biofuel in biofuels]
        assert hidden_gpl.code not in [biofuel["code"] for biofuel in biofuels]
        assert all(biofuel["compatible_gpl"] is False for biofuel in biofuels)

        producer.has_biogpl = True
        producer.save(update_fields=["has_biogpl"])
        response = self.client.get(url)
        assert response.status_code == 200
        biofuels = response.json()
        assert next(biofuel for biofuel in biofuels if biofuel["code"] == visible_gpl.code)["compatible_gpl"] is True
        assert hidden_gpl.code not in [biofuel["code"] for biofuel in biofuels]

    def test_get_materials(self):
        Material.objects.get_or_create(code="H2-BIO", defaults={"name": "Bio-H2", "unit": Material.KG})
        Material.objects.get_or_create(code="H2-RFNBO", defaults={"name": "RFNBO-H2", "unit": Material.KG})
        Material.objects.create(code="H2-INACTIVE", name="Inactive H2", unit=Material.KG, is_active=False)

        response = self.client.get(reverse("resources-materials"))
        assert response.status_code == 200
        codes = [material["code"] for material in response.json()]
        assert "H2-BIO" in codes
        assert "H2-RFNBO" in codes
        assert "H2-INACTIVE" not in codes

        response = self.client.get(reverse("resources-materials") + "?query=bio")
        assert response.status_code == 200
        assert response.json()[0]["code"] == "H2-BIO"

    def test_get_sites(self):
        country = Pays.objects.get(code_pays="FR")
        Site.objects.create(name="Hydrogen station", site_type=Site.H2_REFUELING_STATION, country=country)
        Site.objects.create(name="Other site", site_type=Site.OTHER, country=country)
        Site.objects.create(name="Disabled station", site_type=Site.H2_REFUELING_STATION, country=country, is_enabled=False)

        response = self.client.get(reverse("resources-sites"), {"site_type": Site.H2_REFUELING_STATION})

        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["name"] == "Hydrogen station"
        assert all(site["site_type"] == Site.H2_REFUELING_STATION for site in data)
        assert data[0]["country"]["code_pays"] == "FR"

        response = self.client.get(reverse("resources-sites"), {"query": "other"})
        assert response.status_code == 200
        assert response.json()[0]["name"] == "Other site"

    def test_get_fossil_fuels(self):
        category = FossilFuelCategory.objects.create(name="Essence")
        FossilFuel.objects.create(
            label="Supercarburant SP95", nomenclature="SP95", fuel_category=category, pci_litre=32.0, iricc_liable=True
        )
        FossilFuel.objects.create(
            label="Gazole routier", nomenclature="GO", fuel_category=category, pci_litre=32.0, iricc_liable=True
        )
        excluded = FossilFuel.objects.create(label="Non-IRICC SP95", nomenclature="EXCLUDED", iricc_liable=False)

        response = self.client.get(reverse("resources-fossil-fuels"))

        assert response.status_code == 200
        assert len(response.json()) >= 2
        assert excluded.pk not in [fuel["id"] for fuel in response.json()]

        response = self.client.get(reverse("resources-fossil-fuels") + "?query=sp95")

        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["nomenclature"] == "SP95"

    def test_get_countries(self):
        # create countries
        Pays.objects.update_or_create(name="Honduras", code_pays="HONDA")
        Pays.objects.update_or_create(name="Voituristan", code_pays="VTN")
        Pays.objects.update_or_create(name="Rose Island", code_pays="RS")
        Pays.objects.update_or_create(name="Catalogne", code_pays="CAT")

        url = "resources-countries"
        response = self.client.get(reverse(url))
        # api works
        assert response.status_code == 200
        # and returns 4 entries
        assert len(response.json()) >= 4
        # check if querying works
        response = self.client.get(reverse(url) + "?query=isl")
        assert response.status_code == 200
        # and returns filtered data
        data = response.json()
        assert len(data) == 1

    def test_get_ges(self):
        pass

    def test_get_entities(self):
        # create entities
        Entity.objects.update_or_create(name="Prod1", entity_type="Producteur")
        Entity.objects.update_or_create(name="op1", entity_type="Opérateur")
        Entity.objects.update_or_create(name="tr1", entity_type="Trader")
        Entity.objects.update_or_create(name="adm1", entity_type="Administration")

        url = "resources-entities"
        response = self.client.get(reverse(url))
        # api works
        assert response.status_code == 200
        # and returns 4 entries
        assert len(response.json()) >= 4
        # check if querying works
        response = self.client.get(reverse(url) + "?query=Prod1")
        assert response.status_code == 200
        # and returns filtered data
        data = response.json()
        assert len(data) == 1

    def test_get_producers(self):
        # create entities
        Entity.objects.update_or_create(name="Prod1", entity_type="Producteur")
        Entity.objects.update_or_create(name="Prod2", entity_type="Producteur")
        Entity.objects.update_or_create(name="op1", entity_type="Opérateur")
        Entity.objects.update_or_create(name="tr1", entity_type="Trader")
        Entity.objects.update_or_create(name="adm1", entity_type="Administration")

        url = "resources-entities"
        filter = "?entity_id=Producteur"
        response = self.client.get(reverse(url) + filter)
        # api works
        assert response.status_code == 200
        # and returns 4 entries
        assert len(response.json()) >= 2
        # check if querying works
        response = self.client.get(reverse(url) + filter + "&query=od2")
        assert response.status_code == 200
        # and returns filtered data
        data = response.json()
        assert len(data) == 1

    def test_get_operators(self):
        # create entities
        Entity.objects.update_or_create(name="Prod1", entity_type="Producteur")
        Entity.objects.update_or_create(name="Prod2", entity_type="Producteur")
        Entity.objects.update_or_create(name="op1", entity_type="Opérateur")
        Entity.objects.update_or_create(name="op2", entity_type="Opérateur")
        Entity.objects.update_or_create(name="tr1", entity_type="Trader")
        Entity.objects.update_or_create(name="adm1", entity_type="Administration")

        url = "resources-entities"
        filter = "?entity_type=Opérateur"
        response = self.client.get(reverse(url) + filter)
        # api works
        assert response.status_code == 200
        # and returns 4 entries
        assert len(response.json()) >= 2
        # check if querying works
        response = self.client.get(reverse(url) + filter + "&query=op2")
        assert response.status_code == 200
        # and returns filtered data
        data = response.json()
        assert len(data) == 1

    def test_get_traders(self):
        # create entities
        Entity.objects.update_or_create(name="Prod1", entity_type="Producteur")
        Entity.objects.update_or_create(name="Prod2", entity_type="Producteur")
        Entity.objects.update_or_create(name="op1", entity_type="Opérateur")
        Entity.objects.update_or_create(name="op2", entity_type="Opérateur")
        Entity.objects.update_or_create(name="tr1", entity_type="Trader")
        Entity.objects.update_or_create(name="tr2", entity_type="Trader")
        Entity.objects.update_or_create(name="adm1", entity_type="Administration")

        url = "resources-entities"
        filter = "?entity_id=Trader"
        response = self.client.get(reverse(url) + filter)
        # api works
        assert response.status_code == 200
        # and returns 4 entries
        assert len(response.json()) >= 2
        # check if querying works
        response = self.client.get(reverse(url) + filter + "&query=tr1")
        assert response.status_code == 200
        # and returns filtered data
        data = response.json()
        assert len(data) == 1

    def test_get_delivery_sites(self):
        # create delivery sites
        fr, _ = Pays.objects.update_or_create(name="France", code_pays="FR")
        Depot.objects.update_or_create(site_type=Site.BIOFUELDEPOT, name="Depot1", customs_id="007", country=fr)
        Depot.objects.update_or_create(site_type=Site.BIOFUELDEPOT, name="Gennevilliers", customs_id="042", country=fr)
        Depot.objects.update_or_create(site_type=Site.BIOFUELDEPOT, name="Gennevilliers 2", customs_id="043", country=fr)
        Depot.objects.update_or_create(site_type=Site.BIOFUELDEPOT, name="Carcassonne", customs_id="044", country=fr)

        url = "resources-depots"
        response = self.client.get(reverse(url))
        # api works
        assert response.status_code == 200
        # and returns 4 entries
        assert len(response.json()) >= 2
        # check if querying works
        response = self.client.get(reverse(url) + "?query=carca")
        assert response.status_code == 200
        # and returns filtered data
        data = response.json()
        assert len(data) == 1

    def test_get_production_sites(self):
        # create production sites
        producer, _ = Entity.objects.update_or_create(name="toto", entity_type="Producteur")
        other_producer, _ = Entity.objects.update_or_create(name="tata", entity_type="Producteur")
        fr, _ = Pays.objects.update_or_create(name="France", code_pays="FR")
        today = datetime.date.today()
        ProductionSite.objects.update_or_create(
            site_type=Site.PRODUCTION_BIOLIQUID,
            name="Usine1",
            created_by_id=producer.id,
            country=fr,
            date_mise_en_service=today,
        )
        ProductionSite.objects.update_or_create(
            site_type=Site.PRODUCTION_BIOLIQUID,
            name="Usine2",
            created_by_id=producer.id,
            country=fr,
            date_mise_en_service=today,
        )
        ProductionSite.objects.update_or_create(
            site_type=Site.PRODUCTION_BIOLIQUID,
            name="Usine3",
            created_by_id=producer.id,
            country=fr,
            date_mise_en_service=today,
        )
        ProductionSite.objects.update_or_create(
            site_type=Site.PRODUCTION_BIOLIQUID,
            name="Usine4",
            created_by_id=other_producer.id,
            country=fr,
            date_mise_en_service=today,
        )

        url = "resources-production-sites"
        response = self.client.get(reverse(url))
        # api works
        assert response.status_code == 200
        # and returns 4 entries
        data = response.json()
        assert len(data) >= 2
        assert set(data[0]) == {"id", "name", "country", "date_mise_en_service", "dc_reference"}
        assert "producer" not in data[0]
        assert "manager_email" not in data[0]
        assert "address" not in data[0]
        # check if querying works
        response = self.client.get(reverse(url) + "?query=ne3")
        assert response.status_code == 200
        # and returns filtered data
        data = response.json()
        assert len(data) == 1
        # check if filtering by producer works
        response = self.client.get(reverse(url) + f"?producer_id={producer.id}")
        assert response.status_code == 200
        # and returns filtered data
        data = response.json()
        assert len(data) == 3

from datetime import date
from decimal import Decimal
from random import randint

from core.factories.sample_data import set_user_access, setup_admin_user, setup_france, setup_regular_user
from core.models import Entity
from entity.factories.entity import EntityFactory
from feedstocks.models import Classification
from solid_biomass.factories import EnergyInstallationFactory
from solid_biomass.models import EnergyInstallation
from traceability.factories import ActionFactory
from traceability.models import Action, Industry, Material, MaterialTag
from traceability.models.material_tag import Tag


def setup_producer() -> Entity:
    producer = EntityFactory(
        name="Producteur de chaleur et d'électricité Test",
        entity_type=Entity.SOLID_BIOMASS_ENERGY_PRODUCER,
        registered_country=setup_france(),
    )
    set_user_access(setup_admin_user(), producer, "ADMIN")
    set_user_access(setup_regular_user(), producer, "RO")
    return producer


def setup_energy_installation(producer: Entity) -> EnergyInstallation:
    return EnergyInstallationFactory(
        producer=producer,
        name="Installation biomasse Test",
        site_siret="12345678900012",
        address="1 rue de la Biomasse",
        postal_code="75001",
        city="Paris",
        country=setup_france(),
        private=False,
        production_type=EnergyInstallation.COGENERATION,
        commissioning_date=date(2020, 1, 1),
    )


def setup_materials() -> tuple[Material, Material, Material]:
    materials = []
    for code, name, category in (
        ("PLQ-REMANENTS", "Plaquettes forestières issues de rémanents", "Plaquettes forestières"),
        ("ECORCES", "Écorces", "Produits connexes des industries de transformation du bois"),
        ("GRAN-AGRICOLE", "Granulés d'origine agricole", "Granulés"),
    ):
        classification, _ = Classification.objects.get_or_create(group="", category=category, subcategory="")
        material, _ = Material.objects.get_or_create(
            code=code, defaults={"name": name, "unit": Material.KG, "classification": classification}
        )
        if material.classification_id is None:
            material.classification = classification
            material.save(update_fields=["classification"])
        MaterialTag.objects.get_or_create(material=material, type=Tag.INDUSTRY, value=Industry.SOLID_BIOMASS)
        materials.append(material)
    return tuple(materials)


def setup_lots(producer: Entity, installation: EnergyInstallation) -> None:
    materials = setup_materials()
    supply_country = setup_france()
    year = date.today().year
    for number, material, quantity, distance_min, distance_max, working_date in (
        (1, materials[0], "125000.000", 1, 500, date(year, 1, 15)),
        (2, materials[1], "84000.000", 500, 2500, date(year, 2, 20)),
        (3, materials[2], "210000.000", 2500, 10000, date(year, 3, 10)),
        (4, materials[0], "67000.000", 10000, None, date(year, 4, 5)),
        (5, materials[1], "95000.000", 1, 500, date(year - 1, 11, 12)),
    ):
        ActionFactory(
            pos_id=f"SB-DEMO-LOT-{number:03d}",
            holder=producer,
            industry=Industry.SOLID_BIOMASS,
            type=Action.CONSUME,
            material=material,
            quantity=Decimal(quantity),
            site=installation,
            supply_country=supply_country,
            shipping_date=working_date,
            shipping_distance_min=distance_min,
            shipping_distance_max=distance_max,
            shipping_method=Action.ROAD,
            working_date=working_date,
            eec=Decimal(randint(200, 800)) / 100,
            el=Decimal(randint(0, 100)) / 100,
            ep=Decimal(randint(100, 400)) / 100,
            etd=Decimal(randint(50, 300)) / 100,
            eu=Decimal(randint(0, 100)) / 100,
            esca=Decimal(randint(0, 50)) / 100,
            eccs=Decimal(randint(0, 50)) / 100,
            eccr=Decimal(randint(0, 50)) / 100,
        )


def create_sample_data():
    producer = setup_producer()
    installation = setup_energy_installation(producer)
    setup_lots(producer, installation)

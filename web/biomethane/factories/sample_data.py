from datetime import date

from biomethane.factories.contract import create_contract_with_amendments
from biomethane.factories.digestate import create_digestate
from biomethane.factories.energy import create_biomethane_energy
from biomethane.factories.injection_site import create_injection_site
from biomethane.factories.production_unit import create_production_unit
from biomethane.factories.supply_plan import create_supply_plan
from biomethane.models import BiomethaneDeclarationPeriod
from biomethane.services.annual_declaration import BiomethaneAnnualDeclarationService
from core.factories.sample_data import set_user_access, setup_admin_user, setup_france, setup_regular_user
from core.models import Entity, MatierePremiere
from entity.factories.entity import EntityFactory
from feedstocks.models import Classification
from feedstocks.models.classification import CATEGORY_PRIMARY_CROPS


def setup_declaration_period():
    """Open the current declaration year for the whole calendar year (local sample data)."""
    declaration_year = BiomethaneAnnualDeclarationService.get_current_declaration_year()
    calendar_year = date.today().year
    BiomethaneDeclarationPeriod.objects.update_or_create(
        year=declaration_year,
        defaults={
            "start_date": date(calendar_year, 1, 1),
            "end_date": date(calendar_year, 12, 31),
        },
    )
    return declaration_year


def setup_feedstocks():
    """Create a small classified catalogue for the sample supply plans."""
    residues, _ = Classification.objects.get_or_create(
        group="Residues", category="Agricole", subcategory="Résidus d'élevage"
    )
    crops, _ = Classification.objects.get_or_create(
        group="Produits", category=CATEGORY_PRIMARY_CROPS, subcategory="Cultures oléagineuses"
    )
    for code, name, classification in (
        ("LISIERS-BOVINS", "Lisiers Bovins", residues),
        ("FUMIER-BOVINS", "Fumier Bovins", residues),
        ("LISIERS-PORCINS", "Lisiers Porcins", residues),
        ("COLZA", "Colza", crops),
    ):
        feedstock, _ = MatierePremiere.objects.get_or_create(
            code=code,
            defaults={
                "name": name,
                "name_en": name,
                "description": "",
                "is_methanogenic": True,
                "classification": classification,
            },
        )
        if not feedstock.is_methanogenic or not feedstock.classification_id:
            feedstock.is_methanogenic = True
            if not feedstock.classification_id:
                feedstock.classification = classification
            feedstock.save(update_fields=["is_methanogenic", "classification"])


def create_sample_data():
    declaration_year = setup_declaration_period()
    setup_feedstocks()
    france = setup_france()

    admin_user = setup_admin_user()
    regular_user = setup_regular_user()

    entity = EntityFactory.create(
        name="Producteur de biométhane Test",
        entity_type=Entity.BIOMETHANE_PRODUCER,
        registered_country=france,
    )

    set_user_access(admin_user, entity, "ADMIN")
    set_user_access(regular_user, entity, "RO")

    provider = EntityFactory.create(
        name="Fournisseur de biométhane Test",
        entity_type=Entity.BIOMETHANE_PROVIDER,
        registered_country=france,
    )
    set_user_access(regular_user, provider, "RO")

    create_contract_with_amendments(entity)
    create_production_unit(entity)
    create_injection_site(entity)
    create_biomethane_energy(entity, declaration_year)
    create_supply_plan(entity, declaration_year)
    create_digestate(entity, declaration_year)

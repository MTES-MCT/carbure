from datetime import date
from decimal import Decimal

from core.factories.sample_data import (
    set_user_access,
    setup_admin_user,
    setup_external_admin_entity,
    setup_france,
    setup_regular_user,
)
from core.models import Entity
from core.models.certificate import GenericCertificate
from core.models.entity import ExternalAdminRights
from entity.factories.entity import EntityFactory
from h2.factories import H2StationFactory
from h2.models import H2Station
from traceability.factories import ActionFactory
from traceability.models import Action, Industry, Material, MaterialTag
from traceability.models.action_status import ActionStatus
from traceability.models.material_tag import Tag


def setup_h2_entity() -> Entity:
    admin_user = setup_admin_user()
    regular_user = setup_regular_user()

    hrs_entity = EntityFactory(
        name="Distributeur H2",
        entity_type=Entity.HRS,
        registered_country=setup_france(),
    )

    admin_h2_entity = setup_external_admin_entity("Admin H2", ExternalAdminRights.H2)

    set_user_access(admin_user, hrs_entity, "ADMIN")
    set_user_access(admin_user, admin_h2_entity, "ADMIN")
    set_user_access(regular_user, hrs_entity, "RO")

    return hrs_entity


def setup_h2_stations() -> tuple[H2Station, H2Station]:
    holder = setup_h2_entity()
    france = setup_france()

    h2_station_paris = H2StationFactory(
        name="Station H2 Paris",
        created_by=holder,
        country=france,
        access_type="PUBLIC",
        distributed_pressure=[350, 700],
        has_personal_vehicle_connector=True,
        storage_capacity=1000,
        distribution_capacity=500,
    )

    h2_station_lyon = H2StationFactory(
        name="Station H2 Lyon",
        created_by=holder,
        country=france,
        access_type="PRIVATE",
        distributed_pressure=[350, 700],
        has_personal_vehicle_connector=True,
        storage_capacity=1000,
        distribution_capacity=500,
    )

    return h2_station_paris, h2_station_lyon


def setup_h2_materials() -> tuple[Material, Material]:
    h2_rfnbo, _ = Material.objects.get_or_create(
        code="H2-RFNBO",
        defaults={
            "name": "Hydrogène RFNBO",
            "description": "Hydrogène renouvelable d'origine non biologique.",
            "lhv": Decimal("120"),
            "unit": Material.KG,
        },
    )
    h2_bio, _ = Material.objects.get_or_create(
        code="H2-BIO",
        defaults={
            "name": "Bio-H2",
            "description": "Hydrogène produit à partir de biomasse.",
            "lhv": Decimal("120"),
            "unit": Material.KG,
        },
    )
    for material in (h2_rfnbo, h2_bio):
        MaterialTag.objects.get_or_create(material=material, type=Tag.INDUSTRY, value=Industry.H2)
    return h2_rfnbo, h2_bio


def setup_h2_consume_lots() -> tuple[Action, Action]:
    holder = setup_h2_entity()
    paris_station, lyon_station = setup_h2_stations()
    h2_rfnbo, h2_bio = setup_h2_materials()

    h2_lot_01 = ActionFactory(
        pos_id="H2-DEMO-INIT-001",
        holder=holder,
        industry=Industry.H2,
        type=Action.CONSUME,
        material=h2_rfnbo,
        quantity=Decimal("120000.000"),
        site=paris_station,
        shipping_date=date(2026, 1, 15),
        shipping_distance_max=25,
        shipping_method=Action.ROAD,
        working_date=date(2026, 1, 15),
    )

    h2_lot_02 = ActionFactory(
        pos_id="H2-DEMO-INIT-002",
        holder=holder,
        industry=Industry.H2,
        type=Action.CONSUME,
        material=h2_bio,
        quantity=Decimal("240000.000"),
        site=lyon_station,
        shipping_date=date(2026, 2, 20),
        shipping_distance_max=80,
        shipping_method=Action.ROAD,
        working_date=date(2026, 2, 20),
    )

    return h2_lot_01, h2_lot_02


def valorize_child(parent: Action) -> Action:
    """Demo certificate. Identified by its parent, because a valorize action has no PoS."""
    child, _created = Action.unannotated.get_or_create(
        parent=parent,
        type=Action.VALORIZE,
        defaults={
            "holder": parent.holder,
            "industry": Industry.H2,
            "quantity": parent.quantity,
            "working_date": parent.working_date,
            "material": None,
            "site": None,
            "shipping_date": None,
            "shipping_distance_max": None,
            "shipping_method": None,
        },
    )
    if child.pos_id is not None:
        child.pos_id = None
        child.save(update_fields=["pos_id"])
    ActionStatus.objects.get_or_create(action=child, status=ActionStatus.CREATED)
    return child


def setup_h2_certificates() -> tuple[Action, Action]:
    holder = setup_h2_entity()
    paris_station, lyon_station = setup_h2_stations()
    h2_rfnbo, h2_bio = setup_h2_materials()

    h2_lot_03 = ActionFactory(
        pos_id="H2-DEMO-INIT-003",
        holder=holder,
        industry=Industry.H2,
        type=Action.CONSUME,
        material=h2_rfnbo,
        quantity=Decimal("180000.000"),
        site=paris_station,
        shipping_date=date(2026, 3, 15),
        shipping_distance_max=40,
        shipping_method=Action.ROAD,
        working_date=date(2026, 3, 15),
        ei=Decimal("1"),
        etd=Decimal("3"),
    )

    h2_lot_04 = ActionFactory(
        pos_id="H2-DEMO-INIT-004",
        holder=holder,
        industry=Industry.H2,
        type=Action.CONSUME,
        material=h2_bio,
        quantity=Decimal("300000.000"),
        site=lyon_station,
        shipping_date=date(2026, 4, 20),
        shipping_distance_max=120,
        shipping_method=Action.ROAD,
        working_date=date(2026, 4, 20),
        ep=Decimal("2"),
        eu=Decimal("4"),
        eccs=Decimal("5"),
    )

    ActionStatus.objects.update_or_create(action=h2_lot_03, status=ActionStatus.ACCEPTED)
    ActionStatus.objects.update_or_create(action=h2_lot_04, status=ActionStatus.ACCEPTED)

    return valorize_child(h2_lot_03), valorize_child(h2_lot_04)


def setup_h2_inherited_material_chain() -> Action:
    """CONSUME lot with no stored material, so the lots page shows the parent's.

    The leaf is a CONSUME (what the H2 lots page lists). Its parent has no material
    either. The material is resolved one step further, on the root CONSUME.
    """
    holder = setup_h2_entity()
    paris_station, _lyon_station = setup_h2_stations()
    h2_rfnbo, _h2_bio = setup_h2_materials()

    parent = ActionFactory(
        pos_id="H2-DEMO-INHERIT-PARENT",
        holder=holder,
        industry=Industry.H2,
        type=Action.CONSUME,
        material=h2_rfnbo,
        quantity=Decimal("80000.000"),
        site=paris_station,
        shipping_date=date(2026, 5, 10),
        shipping_distance_max=30,
        shipping_method=Action.ROAD,
        working_date=date(2026, 5, 10),
    )

    middle = ActionFactory(
        pos_id="H2-DEMO-INHERIT-MIDDLE",
        parent=parent,
        holder=holder,
        industry=Industry.H2,
        type=Action.CONSUME,
        material=None,
        quantity=Decimal("40000.000"),
        site=paris_station,
        shipping_date=date(2026, 6, 12),
        shipping_distance_max=45,
        shipping_method=Action.ROAD,
        working_date=date(2026, 6, 12),
    )

    return ActionFactory(
        pos_id="H2-DEMO-INHERIT-INIT",
        parent=middle,
        holder=holder,
        industry=Industry.H2,
        type=Action.CONSUME,
        material=None,
        quantity=Decimal("20000.000"),
        site=paris_station,
        shipping_date=date(2026, 7, 18),
        shipping_distance_max=60,
        shipping_method=Action.ROAD,
        working_date=date(2026, 7, 18),
    )


def setup_h2_producer_certificates() -> None:
    for certificate_id, holder in (
        ("DEMO-CERTIFHY-001", "Producteur H2 Démo Nord"),
        ("DEMO-CERTIFHY-002", "Producteur H2 Démo Sud"),
        ("DEMO-CERTIFHY-003", "Producteur H2 Démo Ouest"),
    ):
        GenericCertificate.objects.get_or_create(
            certificate_id=certificate_id,
            defaults={
                "certificate_type": GenericCertificate.CERTIFHY,
                "certificate_holder": holder,
                "certificate_issuer": "Organisme de certification Démo",
                "valid_from": date(2025, 1, 1),
                "valid_until": date(2035, 12, 31),
                "last_status_update": date(2025, 1, 1),
                "status": GenericCertificate.VALID,
            },
        )


def create_sample_data():
    setup_h2_producer_certificates()
    setup_h2_entity()
    setup_h2_stations()
    setup_h2_consume_lots()
    setup_h2_certificates()
    setup_h2_inherited_material_chain()

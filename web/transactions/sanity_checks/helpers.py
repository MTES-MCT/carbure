import datetime
from collections import defaultdict
from typing import TypedDict

from certificates.models import DoubleCountingRegistration
from core.models import (
    Biocarburant,
    CarbureLot,
    Entity,
    EntityCertificate,
    GenericCertificate,
    GenericError,
    MatierePremiere,
    Pays,
    SustainabilityDeclaration,
)
from doublecount.models import DoubleCountingProduction
from ml.models import EECStats, EPStats, ETDStats
from producers.models import ProductionSiteInput, ProductionSiteOutput
from transactions.models import Depot, EntitySite, ProductionSite, Site
from transactions.models.year_config import YearConfig

july1st2021 = datetime.date(year=2021, month=7, day=1)


# quickly create a lot error
def generic_error(error, **kwargs):
    d = {
        "display_to_creator": True,
        "display_to_admin": True,
        "display_to_auditor": True,
        "error": error,
    }
    d.update(kwargs)
    return GenericError(**d)


# check if there are some blocking errors in the given list
def has_blocking_errors(errors: list[GenericError]):
    for e in errors:
        if e.is_blocking:
            return True
    return False


# check if the lot is bound to RED II rules
def is_red_ii(lot: CarbureLot):
    if not lot.delivery_date:
        return True
    return lot.delivery_date >= july1st2021


# check if the lot is a delivery to france
def is_french_delivery(lot: CarbureLot):
    return (
        lot.delivery_type
        in [
            CarbureLot.BLENDING,
            CarbureLot.TRADING,
            CarbureLot.STOCK,
            CarbureLot.DIRECT,
            CarbureLot.UNKNOWN,
        ]
        and lot.delivery_site_country
        and lot.delivery_site_country.code_pays == "FR"
    )


# check if the given error is found in the list
def has_error(error, error_list):
    for e in error_list:
        if e.error == error:
            return True
    return False


# select data related to a lot to speed up sanity checks
def enrich_lot(lot):
    queryset = CarbureLot.objects.filter(id=lot.id).select_related(
        "carbure_producer",
        "carbure_supplier",
        "carbure_client",
        "added_by",
        "carbure_production_site",
        "carbure_production_site__country",
        "production_country",
        "carbure_dispatch_site",
        "carbure_dispatch_site__country",
        "dispatch_site_country",
        "carbure_delivery_site",
        "carbure_delivery_site__country",
        "delivery_site_country",
        "feedstock",
        "biofuel",
        "country_of_origin",
        "parent_stock",
        "parent_lot",
    )
    return queryset.get()


class PrefetchedData(TypedDict):
    countries: dict[str, Pays]
    sites: dict[int, Site]
    sitesbyname: dict[str, Site]
    biofuels: dict[str, Biocarburant]
    depots: dict[str, Depot]
    depotsbyname: dict[str, Depot]
    locked_years: list[int]
    my_production_sites: dict[str, ProductionSite]
    my_vendor_certificates: list[str]
    depotsbyentity: dict[int, list[str]]
    entity_certificates: dict[int, dict[str, EntityCertificate]]
    production_sites: dict[int, dict[str, list[int]]]
    clients: dict[int, Entity]
    clientsbyname: dict[str, Entity]
    certificates: dict[str, GenericCertificate]
    double_counting_certificates: dict[str, list[DoubleCountingRegistration]]
    double_counting_quotas: dict[int, set[tuple[int, int, int]]]
    etd: dict[str, float]
    eec: dict[str, float]
    ep: dict[str, float]


def get_prefetched_data(entity=None):
    data: PrefetchedData = {
        "countries": {},
        "sites": {},
        "sitesbyname": {},
        "biofuels": {},
        "depots": {},
        "depotsbyname": {},
        "locked_years": [],
        "my_production_sites": {},
        "my_vendor_certificates": [],
        "depotsbyentity": {},
        "entity_certificates": {},
        "production_sites": {},
        "clients": {},
        "clientsbyname": {},
        "certificates": {},
        "double_counting_certificates": {},
        "double_counting_quotas": {},
        "etd": {},
        "eec": {},
        "ep": {},
    }

    data["countries"] = {p.code_pays: p for p in Pays.objects.all()}
    data["sites"] = {site.pk: site for site in Site.objects.filter(is_enabled=True)}
    data["sitesbyname"] = {site.name.upper(): site for site in data["sites"].values()}
    data["biofuels"] = {b.code: b for b in Biocarburant.objects.all()}
    data["feedstocks"] = {m.code: m for m in MatierePremiere.biofuel.all()}
    data["depots"] = {d.depot_id: d for d in Depot.objects.all()}
    data["depotsbyname"] = {d.name.upper(): d for d in data["depots"].values()}
    data["locked_years"] = [locked_year.year for locked_year in YearConfig.objects.filter(locked=True)]

    if entity:
        # get only my production sites
        entity_psites = ProductionSite.objects.filter(created_by=entity).prefetch_related(
            "productionsiteinput_set", "productionsiteoutput_set", "productionsitecertificate_set"
        )
        data["my_production_sites"] = {ps.name.upper(): ps for ps in entity_psites}

        # get all my linked certificates
        entity_certs = EntityCertificate.objects.filter(entity=entity)
        data["my_vendor_certificates"] = [c.certificate.certificate_id for c in entity_certs]

    # MAPPING OF ENTITIES AND DELIVERY SITES
    # dict {'entity1': [depot1, depot2], 'entity2': [depot42]}
    depotsbyentities = {}
    associated_depots = EntitySite.objects.select_related("entity", "site__depot").filter(site__in=Depot.objects.all())
    for entitydepot in associated_depots:
        depot = entitydepot.site.depot
        if entitydepot.entity.pk in depotsbyentities:
            depotsbyentities[entitydepot.entity.pk].append(depot.depot_id)
        else:
            depotsbyentities[entitydepot.entity.pk] = [depot.depot_id]
    data["depotsbyentity"] = depotsbyentities

    # MAPPING OF ENTITIES AND THEIR CERTIFICATES
    # dict {'entity1': {'cert1_id': cert1, 'cert2_id': cert2}, 'entity2': {'cert14_id': cert14}}
    entity_certificates = {}
    certificates = EntityCertificate.objects.select_related("entity", "certificate").all()
    for entitycertificate in certificates:
        if entitycertificate.entity.pk not in entity_certificates:
            entity_certificates[entitycertificate.entity.pk] = {}
        entity_certificates[entitycertificate.entity.pk][entitycertificate.certificate.certificate_id] = entitycertificate
    data["entity_certificates"] = entity_certificates

    # MAPPING OF PRODUCTION SITES AND THEIR INPUT/OUTPUTS
    production_sites = {}
    all_ps = ProductionSite.objects.all()
    all_ps_inputs = ProductionSiteInput.objects.values("production_site_id", "matiere_premiere_id")
    all_ps_outputs = ProductionSiteOutput.objects.values("production_site_id", "biocarburant_id")

    feedstock_by_ps = {}
    for input in all_ps_inputs:
        production_site_id = input["production_site_id"]
        matiere_premiere_id = input["matiere_premiere_id"]
        if production_site_id not in feedstock_by_ps:
            feedstock_by_ps[production_site_id] = []
        feedstock_by_ps[production_site_id].append(matiere_premiere_id)

    biofuel_by_ps = {}
    for output in all_ps_outputs:
        production_site_id = output["production_site_id"]
        biocarburant_id = output["biocarburant_id"]
        if production_site_id not in biofuel_by_ps:
            biofuel_by_ps[production_site_id] = []
        biofuel_by_ps[production_site_id].append(biocarburant_id)

    for psite in list(all_ps):
        production_sites[psite.pk] = {}
        # [mp['matiere_premiere_id'] for mp in psite.productionsiteinput_set.all().values('matiere_premiere_id')]
        production_sites[psite.pk]["feedstock_ids"] = feedstock_by_ps.get(psite.pk, [])
        # [bc['biocarburant_id'] for bc in psite.productionsiteoutput_set.all().values('biocarburant_id')]
        production_sites[psite.pk]["biofuel_ids"] = biofuel_by_ps.get(psite.pk, [])
    data["production_sites"] = production_sites

    # CLIENTS
    client_entities = list(
        Entity.objects.filter(
            entity_type__in=[Entity.PRODUCER, Entity.OPERATOR, Entity.TRADER, Entity.POWER_OR_HEAT_PRODUCER]
        )
    )
    data["clients"] = {c.pk: c for c in client_entities}
    data["clientsbyname"] = {c.name.upper(): c for c in client_entities}

    # CERTIFICATES
    lastyear = datetime.date.today() - datetime.timedelta(days=365)
    certs = GenericCertificate.objects.filter(valid_until__gte=lastyear).values(
        "certificate_id", "valid_from", "valid_until"
    )
    data["certificates"] = {c["certificate_id"].upper(): c for c in certs}

    # for each different DC agreement id, we store a list of agreements
    # this allows dealing with duplicated DC agreements (Ryssen + BAE)
    dc_certs = DoubleCountingRegistration.objects.select_related("production_site")
    for dc_cert in dc_certs:
        dc_cert_id = dc_cert.certificate_id
        if dc_cert_id not in data["double_counting_certificates"]:
            data["double_counting_certificates"][dc_cert_id] = []
        data["double_counting_certificates"][dc_cert_id].append(dc_cert)

    for application_id, year, biofuel_id, feedstock_id in DoubleCountingProduction.objects.filter(
        approved_quota__gt=0
    ).values_list("dca_id", "year", "biofuel_id", "feedstock_id"):
        data["double_counting_quotas"].setdefault(application_id, set()).add((year, biofuel_id, feedstock_id))

    # ML STATS
    etds = ETDStats.objects.select_related("feedstock").all()
    data["etd"] = {s.feedstock: s.default_value for s in etds}

    eecs = EECStats.objects.select_related("feedstock", "origin").all()
    data["eec"] = {s.feedstock.code + s.origin.code_pays: s for s in eecs}

    eps = EPStats.objects.select_related("feedstock", "biofuel").all()
    data["ep"] = {s.feedstock.code + s.biofuel.code: s for s in eps}

    data["declarations_by_entity"] = defaultdict(dict)
    declarations = SustainabilityDeclaration.objects.filter(declared=True).order_by("entity", "period")
    for declaration in declarations:
        period = declaration.period.year * 100 + declaration.period.month
        data["declarations_by_entity"][declaration.entity_id][period] = True

    return data

from django.db import transaction
from django.db.models import QuerySet

from core.models import CarbureLot, CarbureLotReliabilityScore, GenericCertificate
from transactions.sanity_checks.helpers import get_prefetched_data
from transactions.sanity_checks.sanity_checks import annotate_lots


def recalc_reliability_score(lot: CarbureLot, prefetched_data) -> list[CarbureLotReliabilityScore]:
    """Update the lot's grade in memory and return its unsaved scoring criteria."""
    # data source is producer 3 POINTS
    data_source_is_producer = CarbureLotReliabilityScore(
        lot=lot, item=CarbureLotReliabilityScore.DATA_SOURCE_IS_PRODUCER, max_score=3, score=0
    )
    if lot.carbure_producer is not None:
        data_source_is_producer.score = 3

    # lot declared by both 1 POINT
    lot_declared_both = CarbureLotReliabilityScore(
        lot=lot, item=CarbureLotReliabilityScore.LOT_DECLARED, max_score=1, score=0
    )
    if lot.lot_status == CarbureLot.FROZEN:
        lot_declared_both.score = 1

    # certificates validated by DGEC 2 points
    certificates_validated = CarbureLotReliabilityScore(
        lot=lot,
        item=CarbureLotReliabilityScore.CERTIFICATES_VALIDATED,
        max_score=2,
        score=0,
        meta={"producer_certificate_checked": False, "supplier_certificate_checked": False},
    )
    if (
        lot.carbure_producer
        and lot.carbure_producer.id in prefetched_data["entity_certificates"]
        and lot.production_site_certificate in prefetched_data["entity_certificates"][lot.carbure_producer.id]
        and prefetched_data["entity_certificates"][lot.carbure_producer.id][lot.production_site_certificate].checked_by_admin
    ):
        certificates_validated.meta["producer_certificate_checked"] = True
        certificates_validated.score += 1
    if (
        lot.carbure_supplier
        and lot.carbure_supplier.id in prefetched_data["entity_certificates"]
        and lot.supplier_certificate in prefetched_data["entity_certificates"][lot.carbure_supplier.id]
        and prefetched_data["entity_certificates"][lot.carbure_supplier.id][lot.supplier_certificate].checked_by_admin
    ):
        certificates_validated.meta["supplier_certificate_checked"] = True
        certificates_validated.score += 1

    ### configuration issues
    config = CarbureLotReliabilityScore(
        lot=lot,
        item=CarbureLotReliabilityScore.ANOMALIES_CONFIGURATION,
        max_score=1,
        score=0,
        meta={"feedstock_registered": False, "biofuel_registered": False, "delivery_site_registered": False},
    )
    if lot.carbure_production_site and lot.carbure_production_site.id in prefetched_data["production_sites"]:
        if lot.feedstock.id in prefetched_data["production_sites"][lot.carbure_production_site.id]["feedstock_ids"]:
            config.meta["feedstock_registered"] = True
        if lot.biofuel.id in prefetched_data["production_sites"][lot.carbure_production_site.id]["biofuel_ids"]:
            config.meta["biofuel_registered"] = True

    if lot.carbure_delivery_site and lot.carbure_client:
        if (
            lot.carbure_client.id in prefetched_data["depotsbyentity"]
            and lot.carbure_delivery_site.depot_id in prefetched_data["depotsbyentity"][lot.carbure_client.id]
        ):
            config.meta["delivery_site_registered"] = True
    if config.meta["feedstock_registered"] and config.meta["biofuel_registered"] and config.meta["delivery_site_registered"]:
        config.score = 1

    # certificates
    certificates = CarbureLotReliabilityScore(
        lot=lot,
        item=CarbureLotReliabilityScore.ANOMALIES_CERTIFICATES,
        max_score=1,
        score=0,
        meta={
            "producer_certificate_provided": False,
            "producer_certificate_exists": False,
            "supplier_certificate_provided": False,
            "supplier_certificate_exists": False,
        },
    )
    # certificates are provided
    if lot.production_site_certificate:
        certificates.meta["producer_certificate_provided"] = True
    if lot.supplier_certificate:
        certificates.meta["supplier_certificate_provided"] = True

    # certificates exist in our database
    if lot.production_site_certificate in prefetched_data["checked_certificates"]:
        certificates.meta["producer_certificate_exists"] = prefetched_data["checked_certificates"][
            lot.production_site_certificate
        ]
    elif GenericCertificate.objects.filter(certificate_id=lot.production_site_certificate).count() > 0:
        certificates.meta["producer_certificate_exists"] = True
        prefetched_data["checked_certificates"][lot.production_site_certificate] = True  # add to cache
    else:
        prefetched_data["checked_certificates"][lot.production_site_certificate] = False  # add to cache

    if lot.supplier_certificate in prefetched_data["checked_certificates"]:
        certificates.meta["supplier_certificate_exists"] = prefetched_data["checked_certificates"][lot.supplier_certificate]
    elif GenericCertificate.objects.filter(certificate_id=lot.supplier_certificate).count() > 0:
        certificates.meta["supplier_certificate_exists"] = True
        prefetched_data["checked_certificates"][lot.supplier_certificate] = True  # add to cache
    else:
        prefetched_data["checked_certificates"][lot.supplier_certificate] = False  # add to cache

    if (
        certificates.meta["producer_certificate_provided"]
        and certificates.meta["producer_certificate_exists"]
        and certificates.meta["supplier_certificate_provided"]
        and certificates.meta["supplier_certificate_exists"]
    ):
        certificates.score = 1

    score_entries = [data_source_is_producer, lot_declared_both, certificates_validated, config, certificates]
    nb_points = sum([s.score for s in score_entries])
    if nb_points == 8:
        lot.data_reliability_score = "A"
    elif nb_points >= 6:
        lot.data_reliability_score = "B"
    elif nb_points >= 3:
        lot.data_reliability_score = "C"
    elif nb_points >= 1:
        lot.data_reliability_score = "D"
    else:
        lot.data_reliability_score = "E"
    return score_entries


def bulk_scoring(lots, prefetched_data=None):
    """Recalculate and persist grades and scoring criteria for the selected lots."""
    if not prefetched_data:
        prefetched_data = get_prefetched_data()

    if isinstance(lots, QuerySet):
        lots = annotate_lots(lots)

    # delete scoring entries for the lots
    lotids = [lot.id for lot in lots]
    CarbureLotReliabilityScore.objects.filter(lot_id__in=lotids).delete()
    # recalc score
    clrs = []
    # bulk update lots
    with transaction.atomic():
        for lot in lots:
            clrs_entries = recalc_reliability_score(lot, prefetched_data)
            clrs += clrs_entries
        CarbureLot.objects.bulk_update(lots, ["data_reliability_score"])
        CarbureLotReliabilityScore.objects.bulk_create(clrs)

from django.db import transaction
from django.db.models import QuerySet

from core.models import CarbureLot, CarbureLotReliabilityScore, GenericCertificate
from transactions.sanity_checks.helpers import PrefetchedData, get_prefetched_data
from transactions.sanity_checks.sanity_checks import annotate_lots


def bulk_scoring(lots, prefetched_data: PrefetchedData | None = None):
    """Recalculate and persist grades and scoring criteria for the selected lots."""
    if not prefetched_data:
        prefetched_data = get_prefetched_data()

    if isinstance(lots, QuerySet):
        lots = annotate_lots(lots)

    lot_ids = [lot.id for lot in lots]
    CarbureLotReliabilityScore.objects.filter(lot_id__in=lot_ids).delete()

    with transaction.atomic():
        score_entries = []
        for lot in lots:
            score_entries.extend(recalc_reliability_score(lot, prefetched_data))

        CarbureLot.objects.bulk_update(lots, ["data_reliability_score"])
        CarbureLotReliabilityScore.objects.bulk_create(score_entries)


def recalc_reliability_score(lot: CarbureLot, prefetched_data: PrefetchedData) -> list[CarbureLotReliabilityScore]:
    """Update the lot's grade in memory and return its unsaved scoring criteria."""
    score_entries = [
        _score_data_source_is_producer(lot),
        _score_lot_declared(lot),
        _score_certificates_validated(lot, prefetched_data),
        _score_configuration(lot, prefetched_data),
        _score_certificates(lot, prefetched_data),
    ]
    total_points = sum(entry.score for entry in score_entries)
    lot.data_reliability_score = _grade_for_points(total_points)
    return score_entries


def _score_data_source_is_producer(lot: CarbureLot) -> CarbureLotReliabilityScore:
    """Award three points when the lot has a known CarbuRe producer."""
    producer_known = lot.carbure_producer is not None

    return CarbureLotReliabilityScore(
        lot=lot,
        item=CarbureLotReliabilityScore.DATA_SOURCE_IS_PRODUCER,
        max_score=3,
        score=3 if producer_known else 0,
    )


def _score_lot_declared(lot: CarbureLot) -> CarbureLotReliabilityScore:
    """Award one point when the lot is frozen."""
    lot_frozen = lot.lot_status == CarbureLot.FROZEN

    return CarbureLotReliabilityScore(
        lot=lot,
        item=CarbureLotReliabilityScore.LOT_DECLARED,
        max_score=1,
        score=1 if lot_frozen else 0,
    )


def _score_certificates_validated(lot: CarbureLot, prefetched_data: PrefetchedData) -> CarbureLotReliabilityScore:
    """Award one point for each entity certificate checked by the administration."""

    def certificate_checked(entity, certificate_id):
        if entity is None:
            return False
        certificate = prefetched_data["entity_certificates"].get(entity.id, {}).get(certificate_id)
        return certificate is not None and certificate.checked_by_admin

    meta = {
        "producer_certificate_checked": certificate_checked(lot.carbure_producer, lot.production_site_certificate),
        "supplier_certificate_checked": certificate_checked(lot.carbure_supplier, lot.supplier_certificate),
    }

    score = 0
    if meta["producer_certificate_checked"]:
        score += 1
    if meta["supplier_certificate_checked"]:
        score += 1

    return CarbureLotReliabilityScore(
        lot=lot,
        item=CarbureLotReliabilityScore.CERTIFICATES_VALIDATED,
        max_score=2,
        score=score,
        meta=meta,
    )


def _score_configuration(lot: CarbureLot, prefetched_data: PrefetchedData) -> CarbureLotReliabilityScore:
    """Award one point when the production inputs, outputs and delivery site are registered."""
    meta = {"feedstock_registered": False, "biofuel_registered": False, "delivery_site_registered": False}

    if lot.carbure_production_site:
        production_site = prefetched_data["production_sites"].get(lot.carbure_production_site.id)
        if production_site is not None:
            meta["feedstock_registered"] = lot.feedstock.id in production_site["feedstock_ids"]
            meta["biofuel_registered"] = lot.biofuel.id in production_site["biofuel_ids"]

    if lot.carbure_delivery_site and lot.carbure_client:
        client_depots = prefetched_data["depotsbyentity"].get(lot.carbure_client.id, [])
        meta["delivery_site_registered"] = lot.carbure_delivery_site.depot_id in client_depots

    configuration_registered = (
        meta["feedstock_registered"] and meta["biofuel_registered"] and meta["delivery_site_registered"]
    )

    return CarbureLotReliabilityScore(
        lot=lot,
        item=CarbureLotReliabilityScore.ANOMALIES_CONFIGURATION,
        max_score=1,
        score=1 if configuration_registered else 0,
        meta=meta,
    )


def _score_certificates(lot: CarbureLot, prefetched_data: PrefetchedData) -> CarbureLotReliabilityScore:
    """Award one point when both certificate references are provided and exist in the database."""

    def certificate_exists(certificate_id):
        checked_certificates = prefetched_data["checked_certificates"]
        if certificate_id not in checked_certificates:
            checked_certificates[certificate_id] = GenericCertificate.objects.filter(certificate_id=certificate_id).exists()
        return checked_certificates[certificate_id]

    meta = {
        "producer_certificate_provided": bool(lot.production_site_certificate),
        "producer_certificate_exists": certificate_exists(lot.production_site_certificate),
        "supplier_certificate_provided": bool(lot.supplier_certificate),
        "supplier_certificate_exists": certificate_exists(lot.supplier_certificate),
    }

    certificates_complete = (
        meta["producer_certificate_provided"]
        and meta["producer_certificate_exists"]
        and meta["supplier_certificate_provided"]
        and meta["supplier_certificate_exists"]
    )

    return CarbureLotReliabilityScore(
        lot=lot,
        item=CarbureLotReliabilityScore.ANOMALIES_CERTIFICATES,
        max_score=1,
        score=1 if certificates_complete else 0,
        meta=meta,
    )


def _grade_for_points(points: float) -> str:
    if points == 8:
        return "A"
    if points >= 6:
        return "B"
    if points >= 3:
        return "C"
    if points >= 1:
        return "D"
    return "E"

from enum import StrEnum
from typing import TypedDict

from core.models import CarbureLot, EntityCertificate, GenericCertificate
from producers.models import ProductionSiteInput, ProductionSiteOutput
from transactions.models import EntitySite


class ScoringData(TypedDict):
    validated_certificates: set[tuple[int, str]]
    registered_feedstocks: set[tuple[int, str]]
    registered_biofuels: set[tuple[int, str]]
    registered_delivery_sites: set[tuple[int, int]]
    certificates: set[str]


class ScoreType(StrEnum):
    DATA_SOURCE_IS_PRODUCER = "DATA_SOURCE_IS_PRODUCER"
    LOT_DECLARED = "LOT_DECLARED"
    CERTIFICATES_VALIDATED = "CERTIFICATES_VALIDATED"
    ANOMALIES_CONFIGURATION = "ANOMALIES_CONFIGURATION"
    ANOMALIES_CERTIFICATES = "ANOMALIES_CERTIFICATES"


class ScoreEntry(TypedDict):
    item: ScoreType
    max_score: int
    score: int
    meta: dict[str, bool] | None


def get_prefetched_data(lots: list[CarbureLot]) -> ScoringData:
    """Fetch the membership checks needed by the three criteria that use related data."""
    entity_ids = {lot.carbure_producer_id for lot in lots} | {lot.carbure_supplier_id for lot in lots}
    site_ids = {lot.carbure_production_site_id for lot in lots}
    certificate_ids = {
        reference for lot in lots for reference in (lot.production_site_certificate, lot.supplier_certificate) if reference
    }

    return {
        "validated_certificates": set(
            EntityCertificate.objects.filter(
                entity_id__in=entity_ids,
                certificate__certificate_id__in=certificate_ids,
                checked_by_admin=True,
            ).values_list("entity_id", "certificate__certificate_id")
        ),
        "registered_feedstocks": set(
            ProductionSiteInput.objects.filter(
                production_site_id__in=site_ids,
            ).values_list("production_site_id", "matiere_premiere_id")
        ),
        "registered_biofuels": set(
            ProductionSiteOutput.objects.filter(
                production_site_id__in=site_ids,
            ).values_list("production_site_id", "biocarburant_id")
        ),
        "registered_delivery_sites": set(
            EntitySite.objects.filter(
                entity_id__in={lot.carbure_client_id for lot in lots},
                site_id__in={lot.carbure_delivery_site_id for lot in lots},
            ).values_list("entity_id", "site_id")
        ),
        "certificates": set(
            GenericCertificate.objects.filter(
                certificate_id__in=certificate_ids,
            ).values_list("certificate_id", flat=True)
        ),
    }


def bulk_scoring(lots):
    """Recalculate and persist only the final grades for the selected lots."""
    lots = list(lots)
    if not lots:
        return
    prefetched_data = get_prefetched_data(lots)

    for lot in lots:
        recalc_reliability_score(lot, prefetched_data)

    CarbureLot.objects.bulk_update(lots, ["data_reliability_score"])


def recalc_reliability_score(lot: CarbureLot, prefetched_data: ScoringData) -> list[ScoreEntry]:
    """Update the lot's grade in memory and return its scoring criteria."""
    score_entries = get_reliability_score_details(lot, prefetched_data)
    total_points = sum(entry["score"] for entry in score_entries)
    lot.data_reliability_score = _grade_for_points(total_points)
    return score_entries


def get_reliability_score_details(lot: CarbureLot, prefetched_data: ScoringData | None = None) -> list[ScoreEntry]:
    """Compute the current breakdown without changing or persisting the lot's grade."""
    if prefetched_data is None:
        prefetched_data = get_prefetched_data([lot])
    return [
        _score_data_source_is_producer(lot),
        _score_lot_declared(lot),
        _score_certificates_validated(lot, prefetched_data),
        _score_configuration(lot, prefetched_data),
        _score_certificates(lot, prefetched_data),
    ]


def _score_data_source_is_producer(lot: CarbureLot) -> ScoreEntry:
    """Award three points when the lot has a known CarbuRe producer."""
    producer_known = lot.carbure_producer_id is not None

    return ScoreEntry(
        item=ScoreType.DATA_SOURCE_IS_PRODUCER,
        max_score=3,
        score=3 if producer_known else 0,
        meta=None,
    )


def _score_lot_declared(lot: CarbureLot) -> ScoreEntry:
    """Award one point when the lot is frozen."""
    lot_frozen = lot.lot_status == CarbureLot.FROZEN

    return ScoreEntry(
        item=ScoreType.LOT_DECLARED,
        max_score=1,
        score=1 if lot_frozen else 0,
        meta=None,
    )


def _score_certificates_validated(lot: CarbureLot, prefetched_data: ScoringData) -> ScoreEntry:
    """Award one point for each entity certificate checked by the administration."""

    meta = {
        "producer_certificate_checked": (lot.carbure_producer_id, lot.production_site_certificate)
        in prefetched_data["validated_certificates"],
        "supplier_certificate_checked": (lot.carbure_supplier_id, lot.supplier_certificate)
        in prefetched_data["validated_certificates"],
    }

    score = 0
    if meta["producer_certificate_checked"]:
        score += 1
    if meta["supplier_certificate_checked"]:
        score += 1

    return ScoreEntry(
        item=ScoreType.CERTIFICATES_VALIDATED,
        max_score=2,
        score=score,
        meta=meta,
    )


def _score_configuration(lot: CarbureLot, prefetched_data: ScoringData) -> ScoreEntry:
    """Award one point when the production inputs, outputs and delivery site are registered."""
    meta = {
        "feedstock_registered": (lot.carbure_production_site_id, lot.feedstock_id)
        in prefetched_data["registered_feedstocks"],
        "biofuel_registered": (lot.carbure_production_site_id, lot.biofuel_id) in prefetched_data["registered_biofuels"],
        "delivery_site_registered": (lot.carbure_client_id, lot.carbure_delivery_site_id)
        in prefetched_data["registered_delivery_sites"],
    }

    configuration_registered = (
        meta["feedstock_registered"] and meta["biofuel_registered"] and meta["delivery_site_registered"]
    )

    return ScoreEntry(
        item=ScoreType.ANOMALIES_CONFIGURATION,
        max_score=1,
        score=1 if configuration_registered else 0,
        meta=meta,
    )


def _score_certificates(lot: CarbureLot, prefetched_data: ScoringData) -> ScoreEntry:
    """Award one point when both certificate references are provided and exist in the database."""

    meta = {
        "producer_certificate_provided": bool(lot.production_site_certificate),
        "producer_certificate_exists": lot.production_site_certificate in prefetched_data["certificates"],
        "supplier_certificate_provided": bool(lot.supplier_certificate),
        "supplier_certificate_exists": lot.supplier_certificate in prefetched_data["certificates"],
    }

    certificates_complete = (
        meta["producer_certificate_provided"]
        and meta["producer_certificate_exists"]
        and meta["supplier_certificate_provided"]
        and meta["supplier_certificate_exists"]
    )

    return ScoreEntry(
        item=ScoreType.ANOMALIES_CERTIFICATES,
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

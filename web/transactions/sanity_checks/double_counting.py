from certificates.models import DoubleCountingRegistration
from core.carburetypes import CarbureCertificatesErrors, CarbureSanityCheckErrors
from core.models import CarbureLot
from saf.models.constants import SAF_BIOFUEL_TYPES

from .helpers import generic_error


def check_missing_ref_dbl_counting(lot: CarbureLot):
    is_dc = lot.feedstock and lot.feedstock.is_double_compte
    is_saf = lot.biofuel and lot.biofuel.code in SAF_BIOFUEL_TYPES

    if is_dc and not is_saf and not (lot.biofuel and lot.biofuel.compatible_gpl):
        if not lot.production_site_double_counting_certificate:
            return generic_error(
                error=CarbureSanityCheckErrors.MISSING_REF_DBL_COUNTING,
                lot=lot,
                is_blocking=True,
                extra="%s de %s" % (lot.biofuel, lot.feedstock),
                field="production_site_double_counting_certificate",
            )


def check_unknown_double_counting_certificate(lot: CarbureLot, prefetched_data):
    if not lot.production_site_double_counting_certificate:
        return

    is_dc, certificate = get_dc(lot, prefetched_data)

    if is_dc and certificate is None:
        return generic_error(
            error=CarbureCertificatesErrors.UNKNOWN_DOUBLE_COUNTING_CERTIFICATE,
            lot=lot,
            is_blocking=True,
            display_to_recipient=True,
            field="production_site_double_counting_certificate",
        )


def check_expired_double_counting_certificate(lot: CarbureLot, prefetched_data):
    is_dc, certificate = get_dc(lot, prefetched_data)
    if not is_dc or certificate is None:
        return

    dc_last_period = certificate.valid_until.year * 100 + certificate.valid_until.month  # ex 202012

    if dc_last_period < lot.period:
        # 2022-03-22: GC requests that expired dc certificates are blocking after the next declaration.
        # Ex: a certificate expiring at the beginning of June is valid for the June declaration
        return generic_error(
            error=CarbureCertificatesErrors.EXPIRED_DOUBLE_COUNTING_CERTIFICATE,
            display_to_recipient=True,
            is_blocking=True,
            lot=lot,
            field="production_site_double_counting_certificate",
        )
    elif certificate.valid_until < lot.delivery_date:
        # Non blocking
        return generic_error(
            error=CarbureCertificatesErrors.EXPIRED_DOUBLE_COUNTING_CERTIFICATE,
            display_to_recipient=True,
            lot=lot,
            field="production_site_double_counting_certificate",
        )


def check_invalid_double_counting_certificate(lot: CarbureLot, prefetched_data):
    is_dc, certificate = get_dc(lot, prefetched_data)
    if not is_dc or certificate is None:
        return

    if certificate.valid_from > lot.delivery_date:
        return generic_error(
            error=CarbureCertificatesErrors.INVALID_DOUBLE_COUNTING_CERTIFICATE,
            display_to_recipient=True,
            is_blocking=True,
            lot=lot,
        )


def check_inactive_double_counting_certificate(lot: CarbureLot, prefetched_data):
    is_dc, certificate = get_dc(lot, prefetched_data)
    if not is_dc or certificate is None:
        return

    if certificate.status != DoubleCountingRegistration.VALID:
        return generic_error(
            error=CarbureCertificatesErrors.INACTIVE_DOUBLE_COUNTING_CERTIFICATE,
            display_to_recipient=True,
            is_blocking=True,
            lot=lot,
            field="production_site_double_counting_certificate",
        )


def check_double_counting_quota(lot: CarbureLot, prefetched_data):
    if (
        not lot.delivery_date
        or not lot.biofuel_id
        or not lot.feedstock_id
        or lot.production_site_double_counting_certificate == DoubleCountingRegistration.NON_ELIGIBLE_TIRUERT
    ):
        return

    is_dc, certificate = get_dc(lot, prefetched_data)
    if not is_dc or certificate is None:
        return

    quotas = prefetched_data["double_counting_quotas"].get(certificate.application_id, set())
    if (lot.delivery_date.year, lot.biofuel_id, lot.feedstock_id) not in quotas:
        return generic_error(
            error=CarbureCertificatesErrors.DOUBLE_COUNTING_QUOTA_NOT_AUTHORIZED,
            display_to_recipient=True,
            is_blocking=True,
            lot=lot,
            field="production_site_double_counting_certificate",
        )


def check_tiruert_ineligibility(lot: CarbureLot):
    if lot.production_site_double_counting_certificate == DoubleCountingRegistration.NON_ELIGIBLE_TIRUERT:
        return generic_error(
            error=CarbureCertificatesErrors.LOT_NOT_ELIGIBLE_TIRUERT,
            lot=lot,
        )


def get_dc(lot: CarbureLot, prefetched_data):
    # only focus on the original lot, ignore children
    if lot.parent_lot or lot.parent_stock:
        return False, None

    is_dc = lot.feedstock and lot.feedstock.is_double_compte
    dc_cert_id = lot.production_site_double_counting_certificate
    dc_cert_variations = prefetched_data["double_counting_certificates"].get(dc_cert_id, [])

    if len(dc_cert_variations) == 0:
        return is_dc, None

    # pick the DC certificate matching the lot production site
    for dc_cert in dc_cert_variations:
        if (
            not lot.carbure_production_site
            or not dc_cert.production_site
            or dc_cert.production_site == lot.carbure_production_site
        ):
            return is_dc, dc_cert

    return is_dc, None

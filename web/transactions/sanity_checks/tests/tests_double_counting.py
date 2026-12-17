import datetime
from unittest.mock import patch

from django.test import TestCase

from certificates.models import DoubleCountingRegistration
from core.carburetypes import CarbureCertificatesErrors, CarbureSanityCheckErrors
from core.models import Biocarburant, MatierePremiere
from doublecount.models import DoubleCountingApplication, DoubleCountingProduction
from saf.models.constants import SAF_BIOFUEL_TYPES
from transactions.factories import CarbureLotFactory
from transactions.models import ProductionSite

from ..helpers import enrich_lot, get_prefetched_data, has_error
from ..sanity_checks import sanity_checks


class DoubleCountingSanityChecksTest(TestCase):
    quota_error = "DOUBLE_COUNTING_QUOTA_NOT_AUTHORIZED"
    fixtures = [
        "json/biofuels.json",
        "json/feedstock.json",
        "json/countries.json",
        "json/entities.json",
        "json/depots.json",
        "json/ml.json",
        "json/entities_sites.json",
    ]

    def setUp(self):
        self.dc_feedstock = MatierePremiere.biofuel.filter(is_double_compte=True).first()
        self.other_feedstock = MatierePremiere.biofuel.exclude(is_double_compte=True).first()

        self.dc_biofuel = Biocarburant.objects.get(code="ETH")
        self.saf_biofuel = Biocarburant.objects.filter(code__in=SAF_BIOFUEL_TYPES).first()

        self.production_site = ProductionSite.objects.first()
        self.producer = self.production_site.created_by

        self.old_dc_cert = DoubleCountingRegistration.objects.create(
            certificate_id="FR_00999_2021",
            production_site=self.production_site,
            valid_from=datetime.date(2021, 1, 1),
            valid_until=datetime.date(2022, 12, 31),
        )

        self.dc_cert = DoubleCountingRegistration.objects.create(
            certificate_id="FR_00999_2023",
            production_site=self.production_site,
            valid_from=datetime.date(2023, 1, 1),
            valid_until=datetime.date(2024, 12, 31),
        )

        # "future" relative to the lots delivery_date (2023-07-01) used in the tests, not to today
        self.future_dc_cert = DoubleCountingRegistration.objects.create(
            certificate_id="FR_00999_2025",
            production_site=self.production_site,
            valid_from=datetime.date(2025, 1, 1),
            valid_until=datetime.date(2026, 12, 31),
        )

        self.other_production_site = ProductionSite.objects.exclude(entitysite__entity=self.producer).last()

        self.other_dc_cert = DoubleCountingRegistration.objects.create(
            certificate_id="FR_09999_2023",
            production_site=self.other_production_site,
            valid_from=datetime.date(2023, 1, 1),
            valid_until=datetime.date(2024, 12, 31),
        )

        self.free_dc_cert = DoubleCountingRegistration.objects.create(
            certificate_id="FR_99999_2023",
            production_site=None,
            valid_from=datetime.date(2023, 1, 1),
            valid_until=datetime.date(2024, 12, 31),
        )

        self.prefetched_data = get_prefetched_data()

    def run_checks(self, lot, prefetched_data=None):
        return sanity_checks(lot, prefetched_data or self.prefetched_data)

    def create_lot(self, **kwargs):
        lot = CarbureLotFactory.create(**kwargs)
        return enrich_lot(lot)

    def test_missing_ref_dbl_counting(self):
        error = CarbureSanityCheckErrors.MISSING_REF_DBL_COUNTING

        lot = self.create_lot(
            feedstock=self.other_feedstock,
            biofuel=self.dc_biofuel,
            production_site_double_counting_certificate="",
        )

        error_list = self.run_checks(lot)
        assert not has_error(error, error_list)

        lot.feedstock = self.dc_feedstock

        error_list = self.run_checks(lot)
        assert has_error(error, error_list)

        lot.production_site_double_counting_certificate = "FR_00999_2023"

        error_list = self.run_checks(lot)
        assert not has_error(error, error_list)

    def test_missing_ref_dbl_counting_gpl(self):
        """GPL-compatible biofuels do not require a double-counting reference."""
        gpl_biofuel = Biocarburant.objects.create(name="GPL test", code="TEST_GPL", compatible_gpl=True)
        lot = self.create_lot(
            feedstock=self.dc_feedstock,
            biofuel=gpl_biofuel,
            production_site_double_counting_certificate="",
        )

        errors = self.run_checks(lot)
        assert not has_error(CarbureSanityCheckErrors.MISSING_REF_DBL_COUNTING, errors)
        assert not has_error(self.quota_error, errors)

    def test_unknown_double_counting_certificate_unknown_production_site(self):
        error = CarbureCertificatesErrors.UNKNOWN_DOUBLE_COUNTING_CERTIFICATE

        lot = self.create_lot(
            feedstock=self.dc_feedstock,
            biofuel=self.dc_biofuel,
            carbure_producer=None,
            carbure_production_site=None,
        )

        # case 1: unknown production site + unknown DC cert => error
        lot.production_site_double_counting_certificate = "FR_123456789_2050"
        error_list = self.run_checks(lot)
        assert has_error(error, error_list)

        # case 2: unknown production site + known DC cert => ok
        lot.production_site_double_counting_certificate = self.dc_cert.certificate_id
        error_list = self.run_checks(lot)
        assert not has_error(error, error_list)

    def test_unknown_double_counting_certificate_known_production_site(self):
        error = CarbureCertificatesErrors.UNKNOWN_DOUBLE_COUNTING_CERTIFICATE

        lot = self.create_lot(
            feedstock=self.dc_feedstock,
            biofuel=self.dc_biofuel,
            carbure_producer=self.producer,
            carbure_production_site=self.production_site,
        )

        # case 1: known production site + unknown DC cert => error
        lot.production_site_double_counting_certificate = "FR_123456789_2050"
        error_list = self.run_checks(lot)
        assert has_error(error, error_list)

        # case 2: known production site + known DC cert of wrong psite => error
        lot.production_site_double_counting_certificate = self.other_dc_cert.certificate_id
        error_list = self.run_checks(lot)
        assert has_error(error, error_list)

        # case 3: known production site + known DC cert of right psite => ok
        lot.production_site_double_counting_certificate = self.dc_cert.certificate_id
        error_list = self.run_checks(lot)
        assert not has_error(error, error_list)

        # case 4: known production site + known DC cert without linked prod site => ok
        lot.production_site_double_counting_certificate = self.free_dc_cert.certificate_id
        error_list = self.run_checks(lot)
        assert not has_error(error, error_list)

    def test_expired_double_counting_certificate(self):
        error = CarbureCertificatesErrors.EXPIRED_DOUBLE_COUNTING_CERTIFICATE

        lot = self.create_lot(
            feedstock=self.dc_feedstock,
            biofuel=self.dc_biofuel,
            carbure_producer=self.producer,
            carbure_production_site=self.production_site,
            delivery_date=datetime.date(2023, 7, 1),
        )

        # case 1: dc reference is expired
        lot.production_site_double_counting_certificate = self.old_dc_cert.certificate_id
        error_list = self.run_checks(lot)
        assert has_error(error, error_list)

        # case 1: dc reference is up to date
        lot.production_site_double_counting_certificate = self.future_dc_cert.certificate_id
        error_list = self.run_checks(lot)
        assert not has_error(error, error_list)

    def test_invalid_double_counting_certificate(self):
        error = CarbureCertificatesErrors.INVALID_DOUBLE_COUNTING_CERTIFICATE

        lot = self.create_lot(
            feedstock=self.dc_feedstock,
            biofuel=self.dc_biofuel,
            carbure_producer=self.producer,
            carbure_production_site=self.production_site,
            delivery_date=datetime.date(2023, 7, 1),
        )

        # case 1: dc reference is in the future
        lot.production_site_double_counting_certificate = self.future_dc_cert.certificate_id
        error_list = self.run_checks(lot)
        assert has_error(error, error_list)

        # case 1: dc reference is up to date
        lot.production_site_double_counting_certificate = self.dc_cert.certificate_id
        error_list = self.run_checks(lot)
        assert not has_error(error, error_list)

    def test_inactive_double_counting_certificate(self):
        """Test that inactive double counting certificates are correctly identified."""
        error = CarbureCertificatesErrors.INACTIVE_DOUBLE_COUNTING_CERTIFICATE

        lot = self.create_lot(
            feedstock=self.dc_feedstock,
            biofuel=self.dc_biofuel,
            carbure_producer=self.producer,
            carbure_production_site=self.production_site,
            delivery_date=datetime.date(2023, 7, 1),
            production_site_double_counting_certificate=self.dc_cert.certificate_id,
        )

        # case 1: certificate is VALID => ok
        error_list = self.run_checks(lot)
        assert not has_error(error, error_list)

        # case 2: certificate suspended, withdrawn or terminated => blocking error
        for status in [
            DoubleCountingRegistration.SUSPENDED,
            DoubleCountingRegistration.WITHDRAWN,
            DoubleCountingRegistration.TERMINATED,
        ]:
            self.dc_cert.status = status
            self.dc_cert.save()

            error_list = self.run_checks(lot, get_prefetched_data())
            assert has_error(error, error_list), status
            assert next(e for e in error_list if e.error == error).is_blocking

    def test_tiruert_ineligibility_is_non_blocking(self):
        """Test that the TIRUERT-ineligible certificate produces a non-blocking warning."""
        error = CarbureCertificatesErrors.LOT_NOT_ELIGIBLE_TIRUERT
        certificate_id = DoubleCountingRegistration.NON_ELIGIBLE_TIRUERT
        DoubleCountingRegistration.objects.create(
            certificate_id=certificate_id,
            production_site=self.production_site,
            valid_from=datetime.date(2026, 1, 1),
            valid_until=datetime.date(2027, 12, 31),
        )
        lot = self.create_lot(
            feedstock=self.dc_feedstock,
            biofuel=self.dc_biofuel,
            carbure_producer=self.producer,
            carbure_production_site=self.production_site,
            delivery_date=datetime.date(2026, 6, 1),
            production_site_double_counting_certificate=certificate_id,
        )

        error_list = self.run_checks(lot, get_prefetched_data())
        warning = next(e for e in error_list if e.error == error)

        assert not warning.is_blocking
        assert not has_error(self.quota_error, error_list)

    @patch("certificates.models.timezone.localdate", new=lambda: datetime.date(2026, 10, 6))
    def test_computed_status(self):
        self.assertEqual(self.old_dc_cert.computed_status, DoubleCountingRegistration.EXPIRED)

        active_certificate = DoubleCountingRegistration.objects.create(
            certificate_id="FR_00999_ACTIVE",
            production_site=self.production_site,
            valid_from=datetime.date(2025, 1, 1),
            valid_until=datetime.date(2026, 12, 31),
        )
        active_certificate.refresh_from_db()
        self.assertEqual(active_certificate.computed_status, DoubleCountingRegistration.ACTIVE)

        incoming_certificate = DoubleCountingRegistration.objects.create(
            certificate_id="FR_00999_2027",
            production_site=self.production_site,
            valid_from=datetime.date(2027, 1, 1),
            valid_until=datetime.date(2028, 12, 31),
        )
        incoming_certificate.refresh_from_db()
        self.assertEqual(incoming_certificate.computed_status, DoubleCountingRegistration.INCOMING)

        expiring_certificate = DoubleCountingRegistration.objects.create(
            certificate_id="FR_00999_2026_EXPIRING",
            production_site=None,
            valid_from=datetime.date(2025, 1, 1),
            valid_until=datetime.date(2027, 1, 1),
        )
        expiring_certificate.refresh_from_db()
        self.assertEqual(expiring_certificate.computed_status, DoubleCountingRegistration.EXPIRES_SOON)

    def test_no_double_counting_requirement_on_saf(self):
        lot = self.create_lot(
            feedstock=self.dc_feedstock,
            biofuel=self.saf_biofuel,
            production_site_double_counting_certificate="",
        )

        error_list = self.run_checks(lot)

        assert not has_error(CarbureCertificatesErrors.MISSING_REF_DBL_COUNTING, error_list)
        assert not has_error(self.quota_error, error_list)

    def test_quota_requires_positive_approved_amount_for_delivery_year_and_pair(self):
        """Only an approved quota for the exact pair and delivery year authorizes the lot."""
        application = DoubleCountingApplication.objects.create(
            production_site=self.production_site,
            producer=self.producer,
            certificate_id=self.dc_cert.certificate_id,
            period_start=datetime.date(2023, 1, 1),
            period_end=datetime.date(2024, 12, 31),
        )
        self.dc_cert.application = application
        self.dc_cert.save()
        production = DoubleCountingProduction.objects.create(
            dca=application,
            year=2023,
            feedstock=self.dc_feedstock,
            biofuel=self.dc_biofuel,
            approved_quota=1,
        )
        lot = self.create_lot(
            feedstock=self.dc_feedstock,
            biofuel=self.dc_biofuel,
            carbure_production_site=self.production_site,
            production_site_double_counting_certificate=self.dc_cert.certificate_id,
            delivery_date=datetime.date(2023, 7, 1),
        )
        for year, biofuel, feedstock, quota, expected in [
            (2023, self.dc_biofuel, self.dc_feedstock, 1, False),
            (2024, self.dc_biofuel, self.dc_feedstock, 1, True),
            (2023, self.saf_biofuel, self.dc_feedstock, 1, True),
            (2023, self.dc_biofuel, self.other_feedstock, 1, True),
            (2023, self.dc_biofuel, self.dc_feedstock, 0, True),
            (2023, self.dc_biofuel, self.dc_feedstock, -1, True),
        ]:
            with self.subTest(year=year, biofuel=biofuel, feedstock=feedstock, quota=quota):
                production.year = year
                production.biofuel = biofuel
                production.feedstock = feedstock
                production.approved_quota = quota
                production.save()
                errors = self.run_checks(lot, get_prefetched_data())
                quota_errors = [e for e in errors if e.error == self.quota_error]
                self.assertEqual(bool(quota_errors), expected)
                if quota_errors:
                    self.assertTrue(quota_errors[0].is_blocking)

        production.year = 2024
        production.biofuel = self.dc_biofuel
        production.feedstock = self.dc_feedstock
        production.approved_quota = 1
        production.save()
        lot.delivery_date = datetime.date(2024, 1, 1)
        lot.period = 202312
        self.assertFalse(has_error(self.quota_error, self.run_checks(lot, get_prefetched_data())))

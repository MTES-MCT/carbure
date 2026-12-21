from datetime import date
from unittest import TestCase

from core.carburetypes import CarbureSanityCheckErrors
from core.models import CarbureLot, Entity, Pays
from transactions.helpers import (
    INCORRECT_FORMAT_DISPATCH_DATE,
    construct_carbure_lot,
    fill_delivery_data,
    fill_dispatch_data,
)
from transactions.models import Depot, Site
from transactions.sanity_checks.general import check_mac_not_efpe
from transactions.sanity_checks.mandatory import check_missing_carbure_delivery_site


class ConstructCarbureLotTest(TestCase):
    def setUp(self):
        self.prefetched_data = {"biofuels": [], "countries": {}, "depots": [], "feedstocks": [], "sites": {}}

    def test_includes_udb_transaction_id_to_constructed_lot(self):
        data = {"udb_transaction_id": "12345"}
        lot, _ = construct_carbure_lot(self.prefetched_data, Entity(), data)
        self.assertEqual("12345", lot.udb_transaction_id)

    def test_includes_dispatch_date_to_constructed_lot(self):
        data = {"dispatch_date": date(2026, 3, 13)}
        lot, _ = construct_carbure_lot(self.prefetched_data, Entity(), data)
        self.assertEqual(date(2026, 3, 13), lot.dispatch_date)

    def test_returns_error_for_invalid_dispatch_date(self):
        data = {"dispatch_date": "not-a-date"}
        lot, errors = construct_carbure_lot(self.prefetched_data, Entity(), data)

        dispatch_errors = [error for error in errors if error.field == "dispatch_date"]
        self.assertEqual(1, len(dispatch_errors))
        self.assertEqual(INCORRECT_FORMAT_DISPATCH_DATE, dispatch_errors[0].error)
        self.assertTrue(dispatch_errors[0].is_blocking)

    def test_allows_missing_or_unknown_dispatch_site_id(self):
        for site_id in (None, "", 999, "not-an-id"):
            with self.subTest(site_id=site_id):
                lot = CarbureLot(carbure_dispatch_site=Site(pk=1, site_type=Site.EFPE))
                errors = fill_dispatch_data(
                    lot,
                    {"carbure_dispatch_site_id": site_id, "unknown_dispatch_site": "Unknown Dispatch Site"},
                    self.prefetched_data,
                )

                self.assertEqual([], errors)
                self.assertIsNone(lot.carbure_dispatch_site)
                self.assertIsNone(lot.dispatch_site_country)
                self.assertEqual("Unknown Dispatch Site", lot.unknown_dispatch_site)


class FillDeliveryDataTest(TestCase):
    def setUp(self):
        self.entity = Entity(pk=1, entity_type=Entity.OPERATOR)
        self.france = Pays(code_pays="FR")
        self.germany = Pays(code_pays="DE")
        self.prefetched_data = {"depots": {}, "countries": {"FR": self.france, "DE": self.germany}}

    def test_allows_free_text_or_missing_site_for_rfc_and_export(self):
        for delivery_type, country in ((CarbureLot.RFC, "FR"), (CarbureLot.EXPORT, "DE")):
            for site in ("Site libre", ""):
                with self.subTest(delivery_type=delivery_type, site=site):
                    lot = CarbureLot(delivery_type=delivery_type)
                    errors = fill_delivery_data(
                        lot,
                        {"unknown_delivery_site": site, "delivery_site_country_code": country},
                        self.entity,
                        self.prefetched_data,
                    )

                    self.assertEqual([], errors)
                    self.assertIsNone(lot.carbure_delivery_site)
                    self.assertEqual(site, lot.unknown_delivery_site)
                    self.assertEqual(self.prefetched_data["countries"][country], lot.delivery_site_country)
                    self.assertIsNone(check_missing_carbure_delivery_site(lot))

    def test_still_requires_registered_site_for_french_deliveries(self):
        for delivery_type in (
            CarbureLot.BLENDING,
            CarbureLot.TRADING,
            CarbureLot.STOCK,
            CarbureLot.DIRECT,
            CarbureLot.UNKNOWN,
        ):
            with self.subTest(delivery_type=delivery_type):
                lot = CarbureLot(delivery_type=delivery_type)
                fill_delivery_data(
                    lot,
                    {"unknown_delivery_site": "Site libre", "delivery_site_country_code": "FR"},
                    self.entity,
                    self.prefetched_data,
                )

                error = check_missing_carbure_delivery_site(lot)
                self.assertIsNotNone(error)
                self.assertEqual(CarbureSanityCheckErrors.MISSING_CARBURE_DELIVERY_SITE, error.error)
                self.assertTrue(error.is_blocking)

    def test_rfc_registered_site_must_still_be_efpe(self):
        for site_type in (Site.EFS, Site.EFPE):
            with self.subTest(site_type=site_type):
                depot = Depot(pk=1, customs_id="AAA", country=self.france, site_type=site_type)
                self.prefetched_data["depots"] = {depot.depot_id: depot}
                lot = CarbureLot(delivery_type=CarbureLot.RFC)
                errors = fill_delivery_data(
                    lot, {"carbure_delivery_site_depot_id": "AAA"}, self.entity, self.prefetched_data
                )

                self.assertEqual([], errors)
                self.assertEqual(depot, lot.carbure_delivery_site)
                self.assertEqual(self.france, lot.delivery_site_country)
                error = check_mac_not_efpe(lot)
                if site_type == Site.EFS:
                    self.assertIsNotNone(error)
                    self.assertEqual(CarbureSanityCheckErrors.MAC_NOT_EFPE, error.error)
                    self.assertTrue(error.is_blocking)
                else:
                    self.assertIsNone(error)

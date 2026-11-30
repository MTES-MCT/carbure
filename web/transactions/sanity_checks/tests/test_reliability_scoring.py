from datetime import date
from itertools import product

from django.test import TestCase
from django.urls import reverse

from core.models import Biocarburant, CarbureLot, Entity, GenericCertificate, MatierePremiere, UserRights
from core.tests_utils import setup_current_user
from entity.factories.entity import EntityFactory
from producers.models import ProductionSiteInput, ProductionSiteOutput
from transactions.factories.certificate import EntityCertificateFactory, GenericCertificateFactory
from transactions.models import Depot, EntitySite, ProductionSite
from transactions.services.reliability_scoring import (
    bulk_scoring,
    get_prefetched_data,
    get_reliability_score_details,
    recalc_reliability_score,
)


class ReliabilityScoringTest(TestCase):
    """Check scoring rules independently of how individual criteria are stored."""

    @classmethod
    def setUpTestData(cls):
        cls.producer = EntityFactory(name="Score producer", entity_type=Entity.PRODUCER)
        cls.supplier = EntityFactory(name="Score supplier", entity_type=Entity.TRADER)
        cls.recipient = EntityFactory(name="Score client", entity_type=Entity.OPERATOR)
        cls.feedstock = MatierePremiere.objects.create(code="SCORE_MP", name="Score feedstock", is_biofuel_feedstock=True)
        cls.biofuel = Biocarburant.objects.create(code="SCORE_BC", name="Score biofuel")
        cls.production_site = ProductionSite.objects.create(name="Score production site", created_by=cls.producer)
        ProductionSiteInput.objects.create(production_site=cls.production_site, matiere_premiere=cls.feedstock)
        ProductionSiteOutput.objects.create(production_site=cls.production_site, biocarburant=cls.biofuel)
        cls.depot = Depot.objects.create(name="Score depot", customs_id="SCORE_DEPOT", site_type=Depot.EFPE)
        EntitySite.objects.create(entity=cls.recipient, site=cls.depot)
        cls.producer_certificate = GenericCertificateFactory(
            certificate_id="SCORE_PRODUCER", valid_from=date(2025, 1, 1), valid_until=date(2025, 12, 31)
        )
        cls.supplier_certificate = GenericCertificateFactory(
            certificate_id="SCORE_SUPPLIER", valid_from=date(2025, 1, 1), valid_until=date(2025, 12, 31)
        )
        cls.producer_link = EntityCertificateFactory(
            entity=cls.producer, certificate=cls.producer_certificate, checked_by_admin=True, rejected_by_admin=False
        )
        cls.supplier_link = EntityCertificateFactory(
            entity=cls.supplier, certificate=cls.supplier_certificate, checked_by_admin=True, rejected_by_admin=False
        )

    def make_lot(self, **overrides):
        """A fully documented and configured lot, worth eight points by default."""
        fields = {
            "year": 2025,
            "period": 202506,
            "delivery_date": date(2025, 6, 1),
            "lot_status": CarbureLot.FROZEN,
            "added_by": self.producer,
            "carbure_producer": self.producer,
            "carbure_supplier": self.supplier,
            "carbure_client": self.recipient,
            "carbure_production_site": self.production_site,
            "carbure_delivery_site": self.depot,
            "feedstock": self.feedstock,
            "biofuel": self.biofuel,
            "production_site_certificate": self.producer_certificate.certificate_id,
            "supplier_certificate": self.supplier_certificate.certificate_id,
        }
        fields.update(overrides)
        return CarbureLot(**fields)

    def score(self, lot):
        """Adapt the current calculation to plain business data.

        The scenarios below depend on the grade and criteria.
        """
        entries = recalc_reliability_score(lot, get_prefetched_data([lot]))
        return {
            "grade": lot.data_reliability_score,
            "criteria": {
                entry["item"]: {"score": entry["score"], "max_score": entry["max_score"], "meta": entry["meta"]}
                for entry in entries
            },
        }

    def test_fully_documented_lot_gets_eight_points_and_grade_a(self):
        lot = self.make_lot()

        result = self.score(lot)
        entries = result["criteria"]

        self.assertEqual(result["grade"], "A")
        self.assertEqual(
            {item: (entry["score"], entry["max_score"]) for item, entry in entries.items()},
            {
                "DATA_SOURCE_IS_PRODUCER": (3, 3),
                "LOT_DECLARED": (1, 1),
                "CERTIFICATES_VALIDATED": (2, 2),
                "ANOMALIES_CONFIGURATION": (1, 1),
                "ANOMALIES_CERTIFICATES": (1, 1),
            },
        )

    def test_lot_without_supporting_data_gets_zero_points_and_grade_e(self):
        lot = CarbureLot(year=2025, period=202506, lot_status=CarbureLot.DRAFT)

        result = self.score(lot)
        entries = result["criteria"]

        self.assertEqual(result["grade"], "E")
        self.assertEqual(sum(entry["score"] for entry in entries.values()), 0)
        for entry in entries.values():
            if entry["meta"]:
                self.assertTrue(all(value is False for value in entry["meta"].values()))

    def test_known_producer_earns_three_points_regardless_of_who_added_the_lot(self):
        for added_by in (self.producer, self.supplier, self.recipient):
            with self.subTest(added_by=added_by.name):
                lot = self.make_lot(added_by=added_by)
                entry = self.score(lot)["criteria"]["DATA_SOURCE_IS_PRODUCER"]
                self.assertEqual(entry["score"], 3)

    def test_unknown_producer_does_not_earn_producer_points(self):
        lot = self.make_lot(carbure_producer=None, unknown_producer="External producer")

        entry = self.score(lot)["criteria"]["DATA_SOURCE_IS_PRODUCER"]

        self.assertEqual(entry["score"], 0)

    def test_only_frozen_lots_earn_the_declaration_point(self):
        for status in (
            CarbureLot.DRAFT,
            CarbureLot.PENDING,
            CarbureLot.ACCEPTED,
            CarbureLot.REJECTED,
            CarbureLot.FROZEN,
            CarbureLot.DELETED,
            CarbureLot.FLUSHED,
        ):
            with self.subTest(status=status):
                lot = self.make_lot(lot_status=status, declared_by_supplier=True, declared_by_client=True)
                entry = self.score(lot)["criteria"]["LOT_DECLARED"]
                self.assertEqual(entry["score"], 1 if status == CarbureLot.FROZEN else 0)

    def test_frozen_lot_earns_declaration_point_even_without_declaration_flags(self):
        lot = self.make_lot(declared_by_supplier=False, declared_by_client=False)

        entry = self.score(lot)["criteria"]["LOT_DECLARED"]

        self.assertEqual(entry["score"], 1)

    def test_each_admin_checked_entity_certificate_earns_one_point(self):
        for producer_checked, supplier_checked in product((False, True), repeat=2):
            with self.subTest(producer_checked=producer_checked, supplier_checked=supplier_checked):
                self.producer_link.checked_by_admin = producer_checked
                self.producer_link.save()
                self.supplier_link.checked_by_admin = supplier_checked
                self.supplier_link.save()

                entry = self.score(self.make_lot())["criteria"]["CERTIFICATES_VALIDATED"]

                self.assertEqual(entry["score"], int(producer_checked) + int(supplier_checked))
                self.assertEqual(
                    entry["meta"],
                    {"producer_certificate_checked": producer_checked, "supplier_certificate_checked": supplier_checked},
                )

    def test_certificate_validation_requires_the_link_to_the_correct_entity(self):
        # Both certificates still exist and are checked, but belong to the other participant.
        self.producer_link.entity = self.supplier
        self.producer_link.save()
        self.supplier_link.entity = self.producer
        self.supplier_link.save()

        entry = self.score(self.make_lot())["criteria"]["CERTIFICATES_VALIDATED"]

        self.assertEqual(entry["score"], 0)
        self.assertEqual(entry["meta"], {"producer_certificate_checked": False, "supplier_certificate_checked": False})

    def test_missing_producer_or_supplier_does_not_earn_its_validation_point(self):
        for field, meta_key in (
            ("carbure_producer", "producer_certificate_checked"),
            ("carbure_supplier", "supplier_certificate_checked"),
        ):
            with self.subTest(field=field):
                entry = self.score(self.make_lot(**{field: None}))["criteria"]["CERTIFICATES_VALIDATED"]
                self.assertEqual(entry["score"], 1)
                self.assertFalse(entry["meta"][meta_key])

    def test_configuration_point_requires_registered_feedstock_biofuel_and_delivery_site(self):
        for feedstock_registered, biofuel_registered, delivery_site_registered in product((False, True), repeat=3):
            with self.subTest(
                feedstock=feedstock_registered, biofuel=biofuel_registered, delivery_site=delivery_site_registered
            ):
                # Change the site's configuration rather than substituting a fabricated prefetch result.
                ProductionSiteInput.objects.filter(production_site=self.production_site).delete()
                ProductionSiteOutput.objects.filter(production_site=self.production_site).delete()
                EntitySite.objects.filter(entity=self.recipient, site=self.depot).delete()
                if feedstock_registered:
                    ProductionSiteInput.objects.create(production_site=self.production_site, matiere_premiere=self.feedstock)
                if biofuel_registered:
                    ProductionSiteOutput.objects.create(production_site=self.production_site, biocarburant=self.biofuel)
                if delivery_site_registered:
                    EntitySite.objects.create(entity=self.recipient, site=self.depot)

                entry = self.score(self.make_lot())["criteria"]["ANOMALIES_CONFIGURATION"]

                self.assertEqual(
                    entry["score"], int(feedstock_registered and biofuel_registered and delivery_site_registered)
                )
                self.assertEqual(
                    entry["meta"],
                    {
                        "feedstock_registered": feedstock_registered,
                        "biofuel_registered": biofuel_registered,
                        "delivery_site_registered": delivery_site_registered,
                    },
                )

    def test_missing_sites_or_client_do_not_earn_configuration_point(self):
        for field, missing_keys in (
            ("carbure_production_site", ("feedstock_registered", "biofuel_registered")),
            ("carbure_delivery_site", ("delivery_site_registered",)),
            ("carbure_client", ("delivery_site_registered",)),
        ):
            with self.subTest(field=field):
                entry = self.score(self.make_lot(**{field: None}))["criteria"]["ANOMALIES_CONFIGURATION"]
                self.assertEqual(entry["score"], 0)
                for key in missing_keys:
                    self.assertFalse(entry["meta"][key])

    def test_configuration_must_match_the_lot_site_and_client(self):
        other_site = ProductionSite.objects.create(name="Unconfigured production site")
        other_client = EntityFactory(name="Client without registered depots", entity_type=Entity.OPERATOR)
        other_feedstock = MatierePremiere.objects.create(code="OTHER_MP", name="Other feedstock", is_biofuel_feedstock=True)
        other_biofuel = Biocarburant.objects.create(code="OTHER_BC", name="Other biofuel")
        other_depot = Depot.objects.create(name="Unregistered depot", customs_id="OTHER_DEPOT", site_type=Depot.EFPE)
        for overrides, expected_meta in (
            (
                {"carbure_production_site": other_site},
                {"feedstock_registered": False, "biofuel_registered": False, "delivery_site_registered": True},
            ),
            (
                {"carbure_client": other_client},
                {"feedstock_registered": True, "biofuel_registered": True, "delivery_site_registered": False},
            ),
            (
                {"feedstock": other_feedstock},
                {"feedstock_registered": False, "biofuel_registered": True, "delivery_site_registered": True},
            ),
            (
                {"biofuel": other_biofuel},
                {"feedstock_registered": True, "biofuel_registered": False, "delivery_site_registered": True},
            ),
            (
                {"carbure_delivery_site": other_depot},
                {"feedstock_registered": True, "biofuel_registered": True, "delivery_site_registered": False},
            ),
        ):
            with self.subTest(overrides=overrides):
                entry = self.score(self.make_lot(**overrides))["criteria"]["ANOMALIES_CONFIGURATION"]
                self.assertEqual(entry["score"], 0)
                self.assertEqual(entry["meta"], expected_meta)

    def test_certificate_point_requires_both_references_to_exist(self):
        cases = (
            (None, False, False),
            ("", False, False),
            ("UNKNOWN", True, False),
            ("known", True, True),
        )
        for producer_case, supplier_case in product(cases, repeat=2):
            producer_ref, producer_provided, producer_exists = producer_case
            supplier_ref, supplier_provided, supplier_exists = supplier_case
            with self.subTest(producer=producer_ref, supplier=supplier_ref):
                lot = self.make_lot(
                    production_site_certificate=self.producer_certificate.certificate_id
                    if producer_exists
                    else producer_ref,
                    supplier_certificate=self.supplier_certificate.certificate_id if supplier_exists else supplier_ref,
                )

                entry = self.score(lot)["criteria"]["ANOMALIES_CERTIFICATES"]

                self.assertEqual(entry["score"], int(producer_exists and supplier_exists))
                self.assertEqual(
                    entry["meta"],
                    {
                        "producer_certificate_provided": producer_provided,
                        "producer_certificate_exists": producer_exists,
                        "supplier_certificate_provided": supplier_provided,
                        "supplier_certificate_exists": supplier_exists,
                    },
                )

    def test_certificate_existence_is_independent_of_admin_validation(self):
        self.producer_link.delete()
        self.supplier_link.delete()

        entries = self.score(self.make_lot())["criteria"]

        self.assertEqual(entries["ANOMALIES_CERTIFICATES"]["score"], 1)
        self.assertEqual(entries["CERTIFICATES_VALIDATED"]["score"], 0)

    def test_scoring_uses_certificate_existence_even_if_expired_at_delivery(self):
        GenericCertificate.objects.filter(pk__in=[self.producer_certificate.pk, self.supplier_certificate.pk]).update(
            valid_until=date(2024, 12, 31), status=GenericCertificate.EXPIRED
        )

        lot = self.make_lot()
        result = self.score(lot)
        entries = result["criteria"]

        self.assertEqual(entries["ANOMALIES_CERTIFICATES"]["score"], 1)
        self.assertEqual(entries["CERTIFICATES_VALIDATED"]["score"], 2)
        self.assertEqual(result["grade"], "A")

    def test_same_certificate_can_cover_producer_and_supplier(self):
        EntityCertificateFactory(
            entity=self.supplier, certificate=self.producer_certificate, checked_by_admin=True, rejected_by_admin=False
        )
        lot = self.make_lot(supplier_certificate=self.producer_certificate.certificate_id)

        result = self.score(lot)
        entries = result["criteria"]

        self.assertEqual(entries["CERTIFICATES_VALIDATED"]["score"], 2)
        self.assertEqual(entries["ANOMALIES_CERTIFICATES"]["score"], 1)
        self.assertEqual(result["grade"], "A")

    def test_grade_for_every_possible_point_total(self):
        # Producer, frozen status, supplier certificate, producer certificate, configuration.
        cases = (
            (0, "E", False, False, False, False, False),
            (1, "D", False, True, False, False, False),
            (2, "D", False, True, True, False, False),
            (3, "C", True, False, False, False, False),
            (4, "C", True, True, False, False, False),
            (5, "C", True, True, True, False, False),
            (6, "B", True, False, True, True, False),
            (7, "B", True, True, True, True, False),
            (8, "A", True, True, True, True, True),
        )
        for points, grade, producer, frozen, supplier_cert, producer_cert, configured in cases:
            with self.subTest(points=points, grade=grade):
                lot = self.make_lot(
                    carbure_producer=self.producer if producer else None,
                    lot_status=CarbureLot.FROZEN if frozen else CarbureLot.DRAFT,
                    supplier_certificate=self.supplier_certificate.certificate_id if supplier_cert else "",
                    production_site_certificate=self.producer_certificate.certificate_id if producer_cert else "",
                    carbure_production_site=self.production_site if configured else None,
                )

                result = self.score(lot)
                entries = result["criteria"]

                self.assertEqual(sum(entry["score"] for entry in entries.values()), points)
                self.assertEqual(result["grade"], grade)

    def test_repeated_calculation_produces_the_same_grade_and_criteria(self):
        for certificate in (self.producer_certificate.certificate_id, "UNKNOWN"):
            with self.subTest(certificate=certificate):
                lot = self.make_lot(production_site_certificate=certificate)

                first = self.score(lot)
                second = self.score(lot)

                self.assertEqual(second, first)

    def test_recalculation_reflects_changes_in_both_directions(self):
        lot = self.make_lot()
        self.assertEqual(self.score(lot)["grade"], "A")

        lot.lot_status = CarbureLot.DRAFT
        result = self.score(lot)
        self.assertEqual(result["grade"], "B")
        self.assertEqual(result["criteria"]["LOT_DECLARED"]["score"], 0)

        lot.lot_status = CarbureLot.FROZEN
        result = self.score(lot)
        self.assertEqual(result["grade"], "A")
        self.assertEqual(result["criteria"]["LOT_DECLARED"]["score"], 1)

    def test_details_use_current_related_data_without_changing_the_stored_grade(self):
        lot = self.make_lot()
        lot.save()
        bulk_scoring([lot])
        before = CarbureLot.objects.filter(pk=lot.pk).values().get()

        self.supplier_link.checked_by_admin = False
        self.supplier_link.save()
        ProductionSiteInput.objects.filter(production_site=self.production_site).delete()

        entries = {entry["item"]: entry for entry in get_reliability_score_details(lot)}

        self.assertEqual(entries["CERTIFICATES_VALIDATED"]["score"], 1)
        self.assertFalse(entries["CERTIFICATES_VALIDATED"]["meta"]["supplier_certificate_checked"])
        self.assertEqual(entries["ANOMALIES_CONFIGURATION"]["score"], 0)
        self.assertFalse(entries["ANOMALIES_CONFIGURATION"]["meta"]["feedstock_registered"])
        self.assertEqual(lot.data_reliability_score, "A")
        after = CarbureLot.objects.filter(pk=lot.pk).values().get()
        self.assertEqual(after, before)

    def test_all_lot_detail_endpoints_recompute_the_breakdown(self):
        lot = self.make_lot()
        lot.save()
        bulk_scoring([lot])
        admin = EntityFactory(entity_type=Entity.ADMIN)
        auditor = EntityFactory(entity_type=Entity.AUDITOR)
        endpoints = (
            ("transactions-lots-details", self.producer, [(self.producer, UserRights.RW)]),
            ("admin-controls-lot-details", admin, [(admin, UserRights.ADMIN)]),
            (
                "transactions-audit-lot-details",
                auditor,
                [(auditor, UserRights.RW), (self.producer, UserRights.AUDITOR)],
            ),
        )

        for endpoint, entity, rights in endpoints:
            with self.subTest(endpoint=endpoint):
                setup_current_user(self, f"{endpoint}@example.com", "Score reader", "password", rights, is_staff=True)
                for checked in (True, False):
                    self.supplier_link.checked_by_admin = checked
                    self.supplier_link.save()

                    response = self.client.get(reverse(endpoint), {"lot_id": lot.pk, "entity_id": entity.pk})

                    self.assertEqual(response.status_code, 200)
                    data = response.json()["data"]
                    self.assertEqual(data["score"], get_reliability_score_details(lot))
                    self.assertEqual(len(data["score"]), 5)
                    for entry in data["score"]:
                        self.assertEqual(set(entry), {"item", "score", "max_score", "meta"})
                    validation = next(entry for entry in data["score"] if entry["item"] == "CERTIFICATES_VALIDATED")
                    self.assertEqual(validation["score"], 1 + int(checked))
                    self.assertEqual(data["lot"]["data_reliability_score"], "A")

    def test_bulk_scoring_persists_grades_for_lists_and_querysets(self):
        for use_queryset in (False, True):
            with self.subTest(use_queryset=use_queryset):
                best = self.make_lot()
                best.save()
                worst = CarbureLot.objects.create(year=2025, period=202506, lot_status=CarbureLot.DRAFT)
                lots = CarbureLot.objects.filter(pk__in=[best.pk, worst.pk]) if use_queryset else [best, worst]

                bulk_scoring(lots)

                best.refresh_from_db()
                worst.refresh_from_db()
                self.assertEqual(best.data_reliability_score, "A")
                self.assertEqual(worst.data_reliability_score, "E")

    def test_bulk_recalculation_updates_selected_grades_and_leaves_other_lots_untouched(self):
        lot = self.make_lot()
        lot.save()
        other = self.make_lot()
        other.save()
        bulk_scoring([lot, other])
        lot.lot_status = CarbureLot.DRAFT
        lot.save()

        for _ in range(2):
            bulk_scoring([lot])

        lot.refresh_from_db()
        other.refresh_from_db()
        self.assertEqual(lot.data_reliability_score, "B")
        self.assertEqual(other.data_reliability_score, "A")

    def test_bulk_scoring_accepts_an_empty_selection(self):
        lot = self.make_lot()
        lot.save()
        bulk_scoring([lot])

        bulk_scoring([])
        bulk_scoring(CarbureLot.objects.none())

        lot.refresh_from_db()
        self.assertEqual(lot.data_reliability_score, "A")

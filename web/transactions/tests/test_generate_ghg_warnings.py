from contextlib import redirect_stderr
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from core.models import Biocarburant, CarbureLot, GenericError, MatierePremiere, Pays
from ml.models import EECStats, EPStats, ETDStats
from ml.scripts.calc_ml_score import calc_ml_score
from ml.scripts.load_data import load_ml_data


class GenerateGhgWarningsTest(TestCase):
    fixtures = ["json/biofuels.json", "json/feedstock.json", "json/countries.json"]

    @classmethod
    def setUpTestData(cls):
        cls.feedstock = MatierePremiere.biofuel.get(code="COLZA")
        cls.biofuel = Biocarburant.objects.get(code="EMHV")
        cls.origin = Pays.objects.get(code_pays="US")
        # Reference statistics must include historical lots outside the selected year.
        CarbureLot.objects.bulk_create(
            [cls.make_lot(year=2025, lot_status=CarbureLot.ACCEPTED, eec=20, ep=20, etd=20) for _ in range(10)]
        )
        cls.flagged = CarbureLot.objects.create(**cls.lot_data(eec=1, ep=1, etd=0.1))
        cls.resolved = CarbureLot.objects.create(**cls.lot_data(eec=12, ep=8, etd=1.5))
        cls.excluded = CarbureLot.objects.create(**cls.lot_data(lot_status=CarbureLot.DELETED, eec=1, ep=1, etd=0.1))
        cls.previous_warning = GenericError.objects.create(lot=cls.flagged, error="EEC_ANORMAL_LOW", acked_by_admin=True)
        for code in ("EEC_ANORMAL_LOW", "EP_ANORMAL_LOW", "ETD_NO_EU_TOO_LOW"):
            GenericError.objects.create(lot=cls.resolved, error=code)
        cls.unrelated = [
            GenericError.objects.create(lot=lot, error=code).pk
            for lot in (cls.flagged, cls.resolved, cls.excluded)
            for code in ("OUTLIER_EEC", "OUTLIER_EP", "OUTLIER_ETD", "GHG_ETD_0")
        ]
        cls.other_year_error = GenericError.objects.create(
            lot=CarbureLot.objects.filter(year=2025).first(), error="EEC_ANORMAL_LOW"
        )

    @classmethod
    def lot_data(cls, **overrides):
        data = {
            "year": 2026,
            "period": 202601,
            "lot_status": CarbureLot.DRAFT,
            "feedstock": cls.feedstock,
            "biofuel": cls.biofuel,
            "country_of_origin": cls.origin,
        }
        data.update(overrides)
        data["period"] = data["year"] * 100 + 1
        return data

    @classmethod
    def make_lot(cls, **overrides):
        return CarbureLot(**cls.lot_data(**overrides))

    def run_command(self, **options):
        output = StringIO()
        call_command("generate_ghg_warnings", year=2026, batch_size=1, stdout=output, **options)
        return output.getvalue()

    def test_refreshes_references_and_recreates_only_scoped_warnings(self):
        etd = ETDStats.objects.create(feedstock=self.feedstock, default_value=99)
        with CaptureQueriesContext(connection) as queries:
            self.run_command()

        deletes = [query for query in queries if query["sql"].startswith("DELETE") and "generic_errors" in query["sql"]]
        self.assertEqual(len(deletes), 1)
        self.assertFalse(any("OFFSET" in query["sql"] for query in queries))

        self.assertEqual(EECStats.objects.get(feedstock=self.feedstock, origin=self.origin).average, 20)
        self.assertEqual(EPStats.objects.get(feedstock=self.feedstock, biofuel=self.biofuel).average, 20)
        etd.refresh_from_db()
        self.assertEqual(etd.default_value, 1.8)
        self.assertEqual(ETDStats.objects.filter(feedstock=self.feedstock).count(), 1)
        self.assertCountEqual(
            GenericError.objects.filter(lot=self.flagged, field__in=["ep", "etd"]).values_list("error", flat=True),
            ["EP_ANORMAL_LOW", "ETD_NO_EU_TOO_LOW"],
        )
        self.assertFalse(GenericError.objects.filter(pk=self.previous_warning.pk).exists())
        self.assertFalse(GenericError.objects.get(lot=self.flagged, error="EEC_ANORMAL_LOW").acked_by_admin)
        self.assertFalse(
            GenericError.objects.filter(
                lot=self.resolved, error__in=["EEC_ANORMAL_LOW", "EP_ANORMAL_LOW", "ETD_NO_EU_TOO_LOW"]
            ).exists()
        )
        self.assertEqual(GenericError.objects.filter(pk__in=self.unrelated).count(), len(self.unrelated))
        self.assertTrue(GenericError.objects.filter(pk=self.other_year_error.pk).exists())
        self.assertEqual(GenericError.objects.filter(lot=self.excluded).count(), 4)

        errors = list(GenericError.objects.order_by("lot_id", "error").values_list("lot_id", "error"))
        self.run_command()
        self.assertEqual(list(GenericError.objects.order_by("lot_id", "error").values_list("lot_id", "error")), errors)

    def test_recalculates_scores_for_eligible_lots_in_selected_year(self):
        scored = CarbureLot.objects.create(**self.lot_data(lot_status=CarbureLot.ACCEPTED, eec=1, ep=1, etd=0.1))
        stderr = StringIO()

        with (
            redirect_stderr(stderr),
            patch("ml.scripts.calc_ml_score.get_prefetched_data", side_effect=AssertionError("References already loaded")),
        ):
            self.run_command()

        scored.refresh_from_db()
        self.assertGreater(scored.ml_scoring, 0)
        self.assertTrue(scored.ml_control_requested)
        self.assertFalse(CarbureLot.objects.filter(year=2025).exclude(ml_scoring=0).exists())
        self.flagged.refresh_from_db()
        self.assertEqual(self.flagged.ml_scoring, 0)
        self.assertEqual(stderr.getvalue(), "")

    def test_dry_run_rolls_back_reference_warning_and_score_changes(self):
        EECStats.objects.create(
            feedstock=self.feedstock, origin=self.origin, nb_lots=1, default_value=1, average=1, stddev=0
        )
        scored = CarbureLot.objects.create(
            **self.lot_data(lot_status=CarbureLot.ACCEPTED, eec=1, ep=1, etd=0.1, ml_scoring=99)
        )
        errors = list(GenericError.objects.order_by("pk").values())

        output = self.run_command(dry_run=True)

        self.assertEqual(output, "Dry run completed. No changes saved.\n")
        self.assertEqual(list(GenericError.objects.order_by("pk").values()), errors)
        self.assertEqual(EECStats.objects.get().average, 1)
        self.assertFalse(EPStats.objects.exists())
        self.assertFalse(ETDStats.objects.exists())
        scored.refresh_from_db()
        self.assertEqual(scored.ml_scoring, 99)
        self.assertFalse(scored.ml_control_requested)

    def test_scoring_query_count_does_not_grow_per_lot(self):
        load_ml_data()
        query_counts = []
        for additional_lots in (1, 9):
            CarbureLot.objects.bulk_create(
                [
                    self.make_lot(
                        lot_status=CarbureLot.ACCEPTED,
                        production_country=self.origin,
                        carbure_id="existing-id",
                        eec=1,
                        ep=1,
                        weight=10,
                    )
                    for _ in range(additional_lots)
                ]
            )
            with CaptureQueriesContext(connection) as queries:
                calc_ml_score(year=2026)
            query_counts.append(len(queries))

        self.assertEqual(query_counts[0], query_counts[1])
        # Scoring must only write scores and control flags, bypassing unrelated save signals.
        scored_lots = CarbureLot.objects.filter(year=2026, lot_status=CarbureLot.ACCEPTED)
        self.assertFalse(scored_lots.exclude(volume=0).exists())
        self.assertFalse(scored_lots.exclude(carbure_id="existing-id").exists())
        for lot in scored_lots:
            self.assertAlmostEqual(lot.ml_scoring, 1.805)
        self.assertFalse(scored_lots.filter(ml_control_requested=False).exists())

        with CaptureQueriesContext(connection) as queries:
            calc_ml_score(year=2026)
        self.assertFalse(any(query["sql"].startswith("UPDATE") for query in queries))

        # A positive score must still request control when the score itself is unchanged.
        scored = scored_lots.first()
        scored_lots.filter(pk=scored.pk).update(ml_control_requested=False)
        calc_ml_score(year=2026)
        scored.refresh_from_db()
        self.assertTrue(scored.ml_control_requested)

    def test_scoring_updates_full_and_partial_batches(self):
        load_ml_data()
        CarbureLot.objects.bulk_create([self.make_lot(lot_status=CarbureLot.ACCEPTED, eec=1, ep=1) for _ in range(5)])

        with CaptureQueriesContext(connection) as queries:
            calc_ml_score(year=2026, batch_size=2)

        updates = [query for query in queries if query["sql"].startswith("UPDATE")]
        self.assertEqual(len(updates), 3)
        scored_lots = CarbureLot.objects.filter(year=2026, lot_status=CarbureLot.ACCEPTED)
        self.assertEqual(scored_lots.count(), 5)
        self.assertFalse(scored_lots.filter(ml_control_requested=False).exists())
        for lot in scored_lots:
            self.assertAlmostEqual(lot.ml_scoring, 1.805)

        with CaptureQueriesContext(connection) as queries:
            calc_ml_score(year=2026, batch_size=2)
        self.assertFalse(any(query["sql"].startswith("UPDATE") for query in queries))

    def test_failure_rolls_back_reference_refresh_and_earlier_batches(self):
        errors = list(GenericError.objects.order_by("pk").values())
        with patch(
            "transactions.management.commands.generate_ghg_warnings.check_eec_anormal_low",
            side_effect=[None, RuntimeError("failed check")],
        ):
            with self.assertRaisesMessage(RuntimeError, "failed check"):
                self.run_command()

        self.assertEqual(list(GenericError.objects.order_by("pk").values()), errors)
        self.assertFalse(EECStats.objects.exists())
        self.assertFalse(EPStats.objects.exists())
        self.assertFalse(ETDStats.objects.exists())

    def test_rejects_non_positive_batch_sizes(self):
        for size in (0, -1):
            with self.subTest(size=size), self.assertRaisesMessage(CommandError, "--batch-size"):
                call_command("generate_ghg_warnings", year=2026, batch_size=size)

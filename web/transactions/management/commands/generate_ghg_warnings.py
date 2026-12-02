from itertools import batched
from time import perf_counter

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.carburetypes import CarbureMLGHGErrors
from core.models import CarbureLot, GenericError
from ml.scripts.calc_ml_score import calc_ml_score
from ml.scripts.load_data import load_ml_data
from transactions.sanity_checks.ghg import check_eec_anormal_low, check_ep_anormal_low, check_etd_no_eu_too_low
from transactions.sanity_checks.helpers import get_prefetched_data


class Command(BaseCommand):
    help = "Refresh GHG references, regenerate EEC, EP and ETD threshold warnings, and recalculate ML scores."

    def add_arguments(self, parser):
        parser.add_argument("--year", type=int, required=True, help="Declaration year to check.")
        parser.add_argument("--batch-size", type=int, default=1000, help="Lots processed per batch (default: 1000).")
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Run without saving reference, warning or score changes.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        batch_size = options["batch_size"]
        if batch_size <= 0:
            raise CommandError("--batch-size must be greater than zero.")

        verbose = options["verbosity"] >= 2
        start = perf_counter()
        load_ml_data()
        if verbose:
            self.stdout.write(f"Refresh reference statistics: {perf_counter() - start:.2f}s")

        start = perf_counter()
        data = get_prefetched_data()
        if verbose:
            self.stdout.write(f"Prefetch check data: {perf_counter() - start:.2f}s")

        start = perf_counter()
        lots = (
            CarbureLot.objects.filter(
                year=options["year"],
                lot_status__in=[CarbureLot.DRAFT, CarbureLot.PENDING, CarbureLot.ACCEPTED, CarbureLot.FROZEN],
            )
            .select_related("feedstock", "biofuel", "country_of_origin")
            .only(
                "eec",
                "ep",
                "etd",
                "feedstock__code",
                "biofuel__code",
                "country_of_origin__code_pays",
                "country_of_origin__is_in_europe",
            )
            .order_by("pk")
        )
        checks = (
            (CarbureMLGHGErrors.EEC_ANORMAL_LOW, check_eec_anormal_low),
            (CarbureMLGHGErrors.EP_ANORMAL_LOW, check_ep_anormal_low),
            (CarbureMLGHGErrors.ETD_NO_EU_TOO_LOW, check_etd_no_eu_too_low),
        )
        GenericError.objects.filter(lot__in=lots, error__in=[code for code, _ in checks]).delete()
        for batch in batched(lots.iterator(chunk_size=batch_size), batch_size):
            for _, check in checks:
                errors = [check(lot, data) for lot in batch]
                errors = [error for error in errors if error is not None]
                GenericError.objects.bulk_create(errors, batch_size=batch_size)
        if verbose:
            self.stdout.write(f"Generate threshold warnings: {perf_counter() - start:.2f}s")

        start = perf_counter()
        calc_ml_score(year=options["year"], show_progress=False, prefetched_data=data)
        if verbose:
            self.stdout.write(f"Calculate ML scores: {perf_counter() - start:.2f}s")

        if options["dry_run"]:
            transaction.set_rollback(True)
            self.stdout.write("Dry run completed. No changes saved.")
        else:
            self.stdout.write(self.style.SUCCESS("GHG warnings and ML scores generated."))

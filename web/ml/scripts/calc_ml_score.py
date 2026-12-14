import argparse
import datetime
import os
from itertools import batched

import django
from django.utils import timezone

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "carbure.settings")
django.setup()

from core.models import CarbureLot  # noqa: E402
from transactions.sanity_checks.helpers import get_prefetched_data  # noqa: E402

DATE_BEGIN = timezone.now() - datetime.timedelta(days=540)  # approx 18 months


def calc_ml_score(year=None, period=None, batch_size=1000, prefetched_data=None):
    if batch_size <= 0:
        raise ValueError("batch_size must be greater than zero.")

    data = prefetched_data if prefetched_data is not None else get_prefetched_data()
    # {s.feedstock: s.default_value for s in ETDStats.objects.select_related('feedstock').all()}
    data["etd"]
    # {s.feedstock.code + s.origin.code_pays: s for s in EECStats.objects.select_related('feedstock', 'origin').all()}
    eec = data["eec"]
    # {s.feedstock.code + s.biofuel.code: s for s in EPStats.objects.select_related('feedstock', 'biofuel').all()}
    ep = data["ep"]

    lots = (
        CarbureLot.objects.select_related("feedstock", "biofuel", "country_of_origin")
        .only(
            "eec",
            "ep",
            "ml_scoring",
            "ml_control_requested",
            "feedstock__code",
            "biofuel__code",
            "country_of_origin__code_pays",
        )
        .filter(
            created_at__gt=DATE_BEGIN,
            lot_status__in=[CarbureLot.ACCEPTED, CarbureLot.FROZEN],
        )
        .order_by("pk")
    )
    if year:
        lots = lots.filter(year=year)
    if period:
        lots = lots.filter(period=period)

    for batch in batched(lots.iterator(chunk_size=batch_size), batch_size):
        changed = []
        for lot in batch:
            score = 0
            # eec penalisation
            if lot.feedstock and lot.country_of_origin:
                key = lot.feedstock.code + lot.country_of_origin.code_pays
                if key in eec:
                    entry = eec[key]
                    if lot.eec < 0.8 * min(entry.default_value, entry.average):
                        score += (
                            (min(entry.default_value, entry.average) - lot.eec) / min(entry.default_value, entry.average)
                        ) ** 2
                    if lot.eec > 1.2 * max(entry.default_value, entry.average):
                        score += (
                            (lot.eec - max(entry.default_value, entry.average)) / max(entry.default_value, entry.average)
                        ) ** 2
            # ep penalisation
            key = lot.feedstock.code + lot.biofuel.code
            if key in ep:
                entry = ep[key]
                if lot.ep < 0.8 * entry.average:
                    score += ((entry.average - lot.ep) / entry.average) ** 2
                if entry.default_value_max_ep > 0 and lot.ep > 1.2 * entry.default_value_max_ep:
                    score += ((lot.ep - entry.default_value_max_ep) / entry.default_value_max_ep) ** 2

            # etd penalisation ###### NOT INCLUDED FOR NOW - fausse les resultats - trop de faux positifs, trop different du premier check  # noqa: E501
            # if lot.feedstock in etd:
            #    default_value = etd[lot.feedstock]
            #    if lot.etd > 2 * default_value and lot.etd > 5:
            #        score += 1 # louche - ETD trop gros
            #    if lot.country_of_origin:
            #        if not lot.country_of_origin.is_in_europe and lot.etd <= default_value:
            #            score += 1 # valeur ETD par defaut sur un lot qui vient de loin
            #        if lot.country_of_origin.is_in_europe and lot.etd == default_value:
            #            score += 0.5 # lot ne vient pas de loin, pas d'effort de calcul
            if lot.ml_scoring != score or (score > 0 and not lot.ml_control_requested):
                lot.ml_scoring = score
                if score > 0:
                    lot.ml_control_requested = True
                changed.append(lot)
        CarbureLot.objects.bulk_update(changed, ["ml_scoring", "ml_control_requested"])


def main():
    parser = argparse.ArgumentParser(description="Calculate machine learning score")
    parser.add_argument("--year", dest="year", action="store", help="year")
    parser.add_argument("--period", dest="period", action="store", help="period")
    parser.add_argument("--batch-size", type=int, default=1000, help="Lots processed per batch (default: 1000).")
    args = parser.parse_args()

    calc_ml_score(args.year, args.period, batch_size=args.batch_size)


if __name__ == "__main__":
    main()

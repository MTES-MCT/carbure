import csv
import logging
import os
from pathlib import Path

import django
from django.db import transaction

if __name__ == "__main__":
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "carbure.settings")
    django.setup()

from tiruert.models import FossilFuel, FossilFuelConsiderationRate  # noqa: E402

logger = logging.getLogger(__name__)


def load_fossil_fuel_consideration_rates(filename=None):
    if filename is None:
        filename = Path(os.environ["CARBURE_HOME"]) / "web/fixtures/csv/fossil_fuel_consideration_rates.csv"

    with open(filename, newline="", encoding="utf-8-sig") as csvfile, transaction.atomic():
        reader = csv.DictReader(csvfile)
        columns = reader.fieldnames or []
        if "fuel" not in columns or len(columns) < 2 or len(set(columns)) != len(columns):
            raise ValueError(f"{filename}: expected a fuel column and unique year columns")
        years = [(column, int(column)) for column in columns if column != "fuel"]
        if len({year for _, year in years}) != len(years):
            raise ValueError(f"{filename}: duplicate years")
        seen_fuels = set()
        for row in reader:
            if None in row or not row["fuel"] or row["fuel"] in seen_fuels:
                raise ValueError(f"{filename}:{reader.line_num}: invalid or duplicate fuel")
            seen_fuels.add(row["fuel"])
            try:
                fuel = FossilFuel.objects.get(nomenclature=row["fuel"])
            except FossilFuel.DoesNotExist:
                logger.error("%s:%s: fossil fuel not found: %s", filename, reader.line_num, row["fuel"])
                continue
            for column, year in years:
                rate = float(row[column])
                if not 0 <= rate <= 1:
                    raise ValueError(f"{filename}:{reader.line_num}: invalid rate for {year}")
                FossilFuelConsiderationRate.objects.update_or_create(
                    fuel=fuel,
                    year=year,
                    defaults={"consideration_rate": rate},
                )


if __name__ == "__main__":
    load_fossil_fuel_consideration_rates()

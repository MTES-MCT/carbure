import csv
import os

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "carbure.settings")
django.setup()

from tiruert.models import FossilFuel, FossilFuelCategory  # noqa: E402

filename = "%s/web/fixtures/csv/fossil_fuels.csv" % (os.environ["CARBURE_HOME"])

with open(filename, newline="", encoding="utf-8-sig") as csvfile:
    reader = csv.DictReader(csvfile)
    fuel_categories = FossilFuelCategory.objects.in_bulk()
    for row in reader:
        nomenclature = row["nomenclature"]
        fuel_category = fuel_categories[int(row["fuel_category"])]
        obj, created = FossilFuel.objects.update_or_create(
            nomenclature=nomenclature,
            defaults={
                "fuel_category": fuel_category,
                "pci_litre": row["pci_litre"],
                "pci_kg": row["pci_kg"],
                "masse_volumique": row["masse_volumique"],
                "label": row["label"],
                "iricc_liable": {"0": False, "1": True}[row["iricc_liable"]],
                "usage": row["usage"],
            },
        )

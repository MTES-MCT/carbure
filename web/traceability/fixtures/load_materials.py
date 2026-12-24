"""Synchronize the material catalog and GHG defaults from the fixture CSV files."""

import csv
import os
from pathlib import Path

import django
from django.db import transaction

if __name__ == "__main__":
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "carbure.settings")
    django.setup()

from core.utils import bulk_update_or_create  # noqa: E402
from feedstocks.models import Classification  # noqa: E402
from traceability.models import Material, MaterialGhgDefault, MaterialTag, RedMaterial  # noqa: E402
from traceability.models.material_tag import Tag  # noqa: E402

MATERIAL_COLUMNS = {"code", "name", "unit"}
GHG_COLUMNS = {"red_code", "distance_min", "distance_max", "eec", "ep", "etd", "eu", "total"}

# The RED code and minimum distance identify a default; the other columns are updated.
GHG_UPDATE_FIELDS = GHG_COLUMNS - {"red_code", "distance_min"}


def load_materials(filename=None):
    if filename is None:
        carbure_home = os.environ.get("CARBURE_HOME")
        fixture_dir = Path(carbure_home) / "web/traceability/fixtures" if carbure_home else Path(__file__).parent
        filename = fixture_dir / "materials.csv"

    filename = Path(filename)

    catalog, columns = read_materials(filename)
    ghg_defaults = read_ghg_defaults(filename.with_name("ghg_defaults.csv"))

    # Keep both fixtures in sync, or roll back the entire import on error.
    with transaction.atomic():
        red_materials = sync_red_materials(catalog, ghg_defaults)
        sync_materials(catalog, red_materials)
        sync_tags(catalog, columns)
        sync_ghg_defaults(ghg_defaults, red_materials)


def read_csv(filename, required_columns, *, allow_empty=()):
    """Read trimmed values, checking required headers and nonempty cells."""
    required_values = required_columns - set(allow_empty)

    with open(filename, newline="", encoding="utf-8-sig") as csvfile:
        reader = csv.DictReader(csvfile)
        columns = set(reader.fieldnames or ())
        missing_columns = required_columns - columns

        if missing_columns:
            raise ValueError(f"{filename}: missing columns: {', '.join(sorted(missing_columns))}")

        rows = []
        for raw_row in reader:
            row = {column: (raw_row[column] or "").strip() for column in columns}
            missing_values = {column for column in required_values if not row[column]}

            if missing_values:
                raise ValueError(f"{filename}:{reader.line_num}: missing values for: {', '.join(sorted(missing_values))}")

            rows.append(row)

    return rows, columns


def read_materials(filename):
    rows, columns = read_csv(filename, MATERIAL_COLUMNS)

    return {row["code"]: row for row in rows}, columns


def read_ghg_defaults(filename):
    rows, _ = read_csv(filename, GHG_COLUMNS, allow_empty={"distance_max"})
    seen_ranges = set()

    for row in rows:
        distance_min = int(row["distance_min"])
        distance_max = int(row["distance_max"]) if row["distance_max"] else None
        key = (row["red_code"], distance_min)

        if key in seen_ranges:
            raise ValueError(f"Duplicate GHG default: {key}")

        if distance_min < 0 or (distance_max is not None and distance_max < distance_min):
            raise ValueError(f"Invalid GHG distance range: {row}")

        seen_ranges.add(key)
        row["distance_min"] = distance_min
        row["distance_max"] = distance_max

    return rows


def sync_red_materials(catalog, ghg_defaults):
    # A RED material may be referenced by either fixture, including defaults alone.
    codes = {row.get("red_code", "") for row in catalog.values()} | {row["red_code"] for row in ghg_defaults}
    codes.discard("")

    existing_codes = set(RedMaterial.objects.filter(code__in=codes).values_list("code", flat=True))
    RedMaterial.objects.bulk_create([RedMaterial(code=code) for code in codes - existing_codes])

    return RedMaterial.objects.filter(code__in=codes).in_bulk(field_name="code")


def sync_materials(catalog, red_materials):
    classifications = {
        category: Classification.objects.get_or_create(group="", category=category, subcategory="")[0]
        for category in {row["category"] for row in catalog.values() if row.get("category")}
    }

    materials = [
        {
            "code": code,
            "name": row["name"],
            "unit": row["unit"],
            "is_active": True,
            "description": row.get("description", ""),
            "ademe_code": row.get("ademe_code") or None,
            "lhv": row.get("lhv") or None,
            "density": row.get("density") or None,
            "classification": classifications.get(row.get("category")),
            "red_material": red_materials.get(row.get("red_code")),
            "is_waste_or_residue": row.get("is_waste_or_residue") or False,
        }
        for code, row in catalog.items()
    ]

    bulk_update_or_create(Material, "code", materials)

    # Retire absent materials instead of deleting records used elsewhere.
    Material.objects.exclude(code__in=catalog).update(is_active=False)


def sync_tags(catalog, columns):
    """Replace tags only for materials and tag types present in the CSV."""
    tag_types = columns & set(Tag.values)

    if not catalog or not tag_types:
        return

    material_ids = dict(Material.objects.filter(code__in=catalog).values_list("code", "pk"))

    desired_tags = {
        (material_ids[code], tag_type, value)
        for code, row in catalog.items()
        for tag_type in tag_types
        for value in row[tag_type].split()
    }

    existing_tags = {
        (material_id, tag_type, value): pk
        for material_id, tag_type, value, pk in MaterialTag.objects.filter(
            material_id__in=material_ids.values(), type__in=tag_types
        ).values_list("material_id", "type", "value", "pk")
    }

    # Keep existing matching tags so their identities remain stable across imports.
    obsolete_ids = [pk for tag, pk in existing_tags.items() if tag not in desired_tags]
    MaterialTag.objects.filter(pk__in=obsolete_ids).delete()

    MaterialTag.objects.bulk_create(
        [
            MaterialTag(material_id=material_id, type=tag_type, value=value)
            for material_id, tag_type, value in desired_tags - existing_tags.keys()
        ]
    )


def sync_ghg_defaults(rows, red_materials):
    """Keep matching distance ranges and remove defaults absent from the CSV."""
    remaining_ids = {
        (red_material_id, distance_min): pk
        for red_material_id, distance_min, pk in MaterialGhgDefault.objects.values_list(
            "red_material_id", "distance_min", "pk"
        )
    }

    to_create = []
    to_update = []

    # Reuse matching IDs; anything left in remaining_ids is no longer in the fixture.
    for row in rows:
        red_material = red_materials[row["red_code"]]
        default = MaterialGhgDefault(
            pk=remaining_ids.pop((red_material.pk, row["distance_min"]), None),
            red_material=red_material,
            distance_min=row["distance_min"],
            **{field: row[field] for field in GHG_UPDATE_FIELDS},
        )

        default.full_clean(validate_unique=False, validate_constraints=False)

        if default.pk is None:
            to_create.append(default)
        else:
            to_update.append(default)

    MaterialGhgDefault.objects.filter(pk__in=remaining_ids.values()).delete()
    MaterialGhgDefault.objects.bulk_create(to_create)
    MaterialGhgDefault.objects.bulk_update(to_update, GHG_UPDATE_FIELDS)


if __name__ == "__main__":
    print("Loading material catalog and GHG defaults...")
    load_materials()
    print("Material catalog and GHG defaults loaded successfully.")

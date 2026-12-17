# ruff: noqa: INP001
"""Convert existing MySQL tables and text columns to utf8mb4_0900_ai_ci.

Usage (with the application's environment):
    uv run --env-file .env python scripts/convert_collation.py --dry-run
    uv run --env-file .env python scripts/convert_collation.py

Bring existing tables and text columns onto a common collation so text comparisons
consistently follow utf8mb4_0900_ai_ci's case- and accent-insensitive rules.
Preserve tables where a third-party library explicitly requires another collation.

Before changing anything, check that the new comparison rules preserve unique
values and valid foreign-key references. Use --dry-run to run these checks and
preview the conversion SQL.

Stop application writes for the whole run. Each table conversion commits separately:
if a later conversion fails, earlier changes remain in place.

Keep foreign-key constraints in place while converting related text columns.
Temporarily suspend their checks on this connection only when needed, verify
references after conversion, and restore the original session setting even on error.
"""

import argparse
import os
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

COLLATION = "utf8mb4_0900_ai_ci"
WEB_ROOT = Path(__file__).resolve().parents[1] / "web"


def convert_collation(connection, protected_tables, dry_run=False):
    """Prepare, validate everything, then display or apply the conversion."""

    if connection.vendor != "mysql":
        raise ValueError("This script requires MySQL with utf8mb4_0900_ai_ci support.")

    # ALTER TABLE commits implicitly: a transaction cannot protect the whole run.
    if connection.in_atomic_block or not connection.get_autocommit():
        raise ValueError("MySQL collation conversion must run outside a transaction, with autocommit enabled.")

    with connection.cursor() as cursor:
        validate_server(cursor)

        # First collect the tables and complete index/constraint definitions.
        plan = build_plan(cursor, protected_tables)

        # Then check the final schema and data before any ALTER or session change.
        # Writes must stay stopped so these checks remain valid until conversion.
        validate_foreign_key_collations(plan)
        validate_unique_keys(cursor, plan.unique_keys)
        validate_foreign_keys(cursor, plan.foreign_keys)

        print(f"> Database: {plan.database}; target collation: {COLLATION}")

        for table in plan.skipped:
            print(f"> Skipping {table}: explicit third-party model collation.")

        if requires_disabled_foreign_key_checks(plan):
            print("> Conversion requires temporarily disabling foreign-key checks on this connection.")

        # Both modes share the preflight checks; only execution changes the session.
        if dry_run:
            for table in plan.tables:
                print(conversion_sql(plan.database, table))
        else:
            apply_plan(cursor, plan)

    print(f"> {'Planned' if dry_run else 'Converted'} {len(plan.tables)} tables.")
    return plan


# Plan preparation: table selection and metadata, without data validation.


@dataclass(frozen=True)
class ConversionPlan:
    database: str
    tables: tuple[str, ...]
    skipped: tuple[str, ...]
    unique_keys: tuple["UniqueKey", ...]
    foreign_keys: tuple["ForeignKey", ...]


def validate_server(cursor):
    cursor.execute("SELECT 1 FROM information_schema.COLLATIONS WHERE COLLATION_NAME = %s", [COLLATION])
    if cursor.fetchone() is None:
        raise ValueError(f"This server does not support {COLLATION}.")


def build_plan(cursor, protected_tables):
    cursor.execute("SELECT DATABASE()")
    database = cursor.fetchone()[0]

    if database is None:
        raise ValueError("Connect to the database to convert using DATABASE_URL.")

    # A table default can already match while individual columns still differ.
    # Select either mismatch, and leave views out of the conversion plan.
    cursor.execute(
        """
        SELECT t.TABLE_NAME FROM information_schema.TABLES t
        WHERE t.TABLE_SCHEMA = DATABASE() AND t.TABLE_TYPE = 'BASE TABLE'
          AND (t.TABLE_COLLATION <> %s OR EXISTS (
              SELECT 1 FROM information_schema.COLUMNS c
              WHERE c.TABLE_SCHEMA = t.TABLE_SCHEMA AND c.TABLE_NAME = t.TABLE_NAME
                AND c.COLLATION_NAME <> %s
          ))
        ORDER BY t.TABLE_NAME
        """,
        [COLLATION, COLLATION],
    )

    candidates = [row[0] for row in cursor.fetchall()]
    tables = tuple(table for table in candidates if table not in protected_tables)
    skipped = tuple(table for table in candidates if table in protected_tables)

    # Retain metadata here; the caller performs all compatibility and data checks.
    return ConversionPlan(
        database,
        tables,
        skipped,
        read_unique_keys(cursor, database, tables) if tables else (),
        read_foreign_keys(cursor, database, tables) if tables else (),
    )


def protected_library_tables(app_registry):
    """Protect entire tables when a library explicitly chooses another collation."""

    protected = set()

    for app in app_registry.get_app_configs():
        # Local app declarations do not exempt Carbure tables from conversion.
        if Path(app.path).resolve().is_relative_to(WEB_ROOT):
            continue

        # Include implicit many-to-many tables owned by library models.
        for model in app.get_models(include_auto_created=True):
            # One explicit conflicting field protects the entire table: ALTER
            # CONVERT changes every text column, not just the table default.
            if any(getattr(field, "db_collation", None) not in (None, "", COLLATION) for field in model._meta.local_fields):
                protected.add(model._meta.db_table)

    return protected


# Unique indexes: keep every component, including numeric columns and prefixes.


@dataclass(frozen=True)
class UniqueKeyColumn:
    # Functional index parts have no COLUMN_NAME; reject them during validation.
    name: str | None
    collation: str | None

    # SUB_PART is the indexed prefix length; None means the entire value.
    prefix_length: int | None


@dataclass(frozen=True)
class UniqueKey:
    name: str
    schema: str
    table: str
    columns: tuple[UniqueKeyColumn, ...]


def read_unique_keys(cursor, database, tables):
    # NON_UNIQUE = 0 includes PRIMARY. Preserve index order and every component,
    # including nontext parts that distinguish otherwise equal text values.
    cursor.execute(
        """
        SELECT s.INDEX_NAME, s.TABLE_NAME, s.COLUMN_NAME, c.COLLATION_NAME, s.SUB_PART
        FROM information_schema.STATISTICS s
        LEFT JOIN information_schema.COLUMNS c
          ON c.TABLE_SCHEMA = s.TABLE_SCHEMA AND c.TABLE_NAME = s.TABLE_NAME AND c.COLUMN_NAME = s.COLUMN_NAME
        WHERE s.TABLE_SCHEMA = DATABASE() AND s.NON_UNIQUE = 0
        ORDER BY s.TABLE_NAME, s.INDEX_NAME, s.SEQ_IN_INDEX
        """
    )

    selected = set(tables)
    grouped = defaultdict(list)

    for name, table, column, collation, prefix_length in cursor.fetchall():
        if table in selected:
            grouped[(name, table)].append(UniqueKeyColumn(column, collation, prefix_length))

    return tuple(UniqueKey(name, database, table, tuple(columns)) for (name, table), columns in grouped.items())


def validate_unique_keys(cursor, unique_keys):
    for key in unique_keys:
        if any(column.name is None for column in key.columns):
            # Current expression values cannot predict evaluation after conversion.
            raise ValueError(
                f"Unique index {key.schema}.{key.table}.{key.name} has a functional key part. "
                "Validate and resolve this index before converting."
            )

        if not any(column.collation not in (None, COLLATION) for column in key.columns):
            continue

        # Reproduce each index component under the future equality rules.
        expressions = []
        required = []

        for column in key.columns:
            expression = quote_identifier(column.name)

            # MySQL allows repeated unique keys when any component is NULL.
            required.append(f"{expression} IS NOT NULL")
            if column.prefix_length is not None:
                # Only the stored prefix participates in this index's uniqueness.
                expression = f"LEFT({expression}, {column.prefix_length})"

            if column.collation is not None:
                expression = f"CONVERT({expression} USING utf8mb4) COLLATE {COLLATION}"
            expressions.append(expression)

        table = f"{quote_identifier(key.schema)}.{quote_identifier(key.table)}"

        # One colliding group is enough to reject conversion of the entire plan.
        cursor.execute(
            f"SELECT 1 FROM {table} WHERE {' AND '.join(required)} "
            f"GROUP BY {', '.join(expressions)} HAVING COUNT(*) > 1 LIMIT 1"
        )

        if cursor.fetchone() is not None:
            raise ValueError(
                f"Unique index {key.schema}.{key.table}.{key.name} has duplicate values under {COLLATION}. "
                "Resolve the collisions before converting."
            )


# Foreign keys: read complete constraints, then check conversion and references.


@dataclass(frozen=True)
class ForeignKeyColumn:
    source: str
    target: str
    source_collation: str | None
    target_collation: str | None


@dataclass(frozen=True)
class ForeignKey:
    name: str
    source_schema: str
    source_table: str
    target_schema: str
    target_table: str
    columns: tuple[ForeignKeyColumn, ...]


def read_foreign_keys(cursor, database, tables):
    """Include incoming, outgoing, self-referencing and cross-schema constraints."""

    # Look in both directions: another schema may reference a table we convert.
    # The column joins also give the current collation at each end of the key.
    cursor.execute(
        """
        SELECT k.CONSTRAINT_NAME, k.TABLE_SCHEMA, k.TABLE_NAME,
               k.REFERENCED_TABLE_SCHEMA, k.REFERENCED_TABLE_NAME,
               k.COLUMN_NAME, k.REFERENCED_COLUMN_NAME, c.COLLATION_NAME, r.COLLATION_NAME
        FROM information_schema.KEY_COLUMN_USAGE k
        JOIN information_schema.COLUMNS c
          ON c.TABLE_SCHEMA = k.TABLE_SCHEMA AND c.TABLE_NAME = k.TABLE_NAME AND c.COLUMN_NAME = k.COLUMN_NAME
        JOIN information_schema.COLUMNS r
          ON r.TABLE_SCHEMA = k.REFERENCED_TABLE_SCHEMA AND r.TABLE_NAME = k.REFERENCED_TABLE_NAME
         AND r.COLUMN_NAME = k.REFERENCED_COLUMN_NAME
        WHERE k.TABLE_SCHEMA = DATABASE() OR k.REFERENCED_TABLE_SCHEMA = DATABASE()
        ORDER BY k.TABLE_SCHEMA, k.TABLE_NAME, k.CONSTRAINT_NAME, k.ORDINAL_POSITION
        """
    )

    selected = {(database, table) for table in tables}
    grouped = defaultdict(list)

    for name, schema, table, ref_schema, ref_table, column, ref_column, collation, ref_collation in cursor.fetchall():
        # Select whole constraints, retaining the ordered pairs of composite keys.
        if (schema, table) in selected or (ref_schema, ref_table) in selected:
            grouped[(name, schema, table, ref_schema, ref_table)].append(
                ForeignKeyColumn(column, ref_column, collation, ref_collation)
            )

    return tuple(ForeignKey(*identity, tuple(columns)) for identity, columns in grouped.items())


def validate_foreign_key_collations(plan):
    """Both sides must agree after conversion, including protected or external tables."""

    selected = {(plan.database, table) for table in plan.tables}

    for key in plan.foreign_keys:
        source_selected = (key.source_schema, key.source_table) in selected
        target_selected = (key.target_schema, key.target_table) in selected

        for column in key.columns:
            # Nontext columns have no collation to reconcile.
            if column.source_collation is None:
                continue

            # Protected and external tables retain their current collation.
            # Temporarily disabling checks cannot fix incompatible final columns.
            source = COLLATION if source_selected else column.source_collation
            target = COLLATION if target_selected else column.target_collation

            if source != target:
                raise ValueError(
                    f"Foreign key {key.source_schema}.{key.source_table}.{key.name} would reference "
                    f"{key.target_schema}.{key.target_table} with an incompatible collation. "
                    "Resolve the protected or external table before converting."
                )


def requires_disabled_foreign_key_checks(plan):
    """Separate ALTERs need checks disabled only when a text FK column changes."""

    selected = {(plan.database, table) for table in plan.tables}

    # Numeric keys and text keys already at the target need no setting change.
    for key in plan.foreign_keys:
        for column in key.columns:
            if (key.source_schema, key.source_table) in selected and column.source_collation not in (None, COLLATION):
                return True
            if (key.target_schema, key.target_table) in selected and column.target_collation not in (None, COLLATION):
                return True

    return False


def validate_foreign_keys(cursor, foreign_keys):
    for key in foreign_keys:
        joins = []
        required = []

        for column in key.columns:
            source = f"child.{quote_identifier(column.source)}"
            target = f"parent.{quote_identifier(column.target)}"

            # A composite reference is exempt when any source component is NULL.
            required.append(f"{source} IS NOT NULL")
            if column.source_collation is not None:
                # Explicit conversion tests future equality before ALTER and uses
                # the same comparison for the verification after conversion.
                source = f"CONVERT({source} USING utf8mb4) COLLATE {COLLATION}"
                target = f"CONVERT({target} USING utf8mb4) COLLATE {COLLATION}"
            joins.append(f"{source} = {target}")

        source_table = f"{quote_identifier(key.source_schema)}.{quote_identifier(key.source_table)}"
        target_table = f"{quote_identifier(key.target_schema)}.{quote_identifier(key.target_table)}"

        # Find a child row for which no parent matches every key component.
        cursor.execute(
            f"SELECT 1 FROM {source_table} child WHERE {' AND '.join(required)} "
            f"AND NOT EXISTS (SELECT 1 FROM {target_table} parent WHERE {' AND '.join(joins)}) LIMIT 1"
        )

        if cursor.fetchone() is not None:
            raise ValueError(
                f"Foreign key {key.source_schema}.{key.source_table}.{key.name} has references "
                f"that do not match under {COLLATION}."
            )


# Application: the same statement is used for dry-run and execution.


def quote_identifier(name):
    return "`" + name.replace("`", "``") + "`"


def conversion_sql(database, table):
    return (
        f"ALTER TABLE {quote_identifier(database)}.{quote_identifier(table)} "
        f"CONVERT TO CHARACTER SET utf8mb4 COLLATE {COLLATION};"
    )


def apply_plan(cursor, plan):
    # None means this run leaves the setting untouched. Otherwise preserve the
    # actual session value, including a caller that already disabled checks.
    original_checks = None

    if requires_disabled_foreign_key_checks(plan):
        cursor.execute("SELECT @@SESSION.foreign_key_checks")
        original_checks = cursor.fetchone()[0]

    try:
        # Keep checks off across both ends of text keys: separate ALTERs can
        # temporarily leave their collations incompatible. No constraints are dropped.
        if original_checks == 1:
            cursor.execute("SET SESSION foreign_key_checks = 0")

        for table in plan.tables:
            # Each successful ALTER commits independently and cannot be rolled back.
            print(f"> Converting {table}...", flush=True)
            cursor.execute(conversion_sql(plan.database, table))

        # Re-enabling checks does not validate existing rows; do that explicitly.
        validate_foreign_keys(cursor, plan.foreign_keys)

    finally:
        # Restore the session even when an ALTER or the reference check raises.
        # This restores a setting; it does not undo tables already converted.
        if original_checks is not None:
            cursor.execute("SET SESSION foreign_key_checks = %s", [original_checks])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--dry-run", action="store_true", help="Validate and print planned SQL without modifying the database."
    )
    args = parser.parse_args()

    # Initialize Django after parsing so --help needs no application environment.
    sys.path.insert(0, str(WEB_ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "carbure.settings")

    import django
    from django.apps import apps
    from django.db import DatabaseError, connection

    django.setup()

    try:
        convert_collation(connection, protected_library_tables(apps), dry_run=args.dry_run)

    except (DatabaseError, ValueError) as exc:
        print(f"Conversion stopped: {exc}", file=sys.stderr)
        print("Any schema changes already completed are not rolled back. Resolve the error and rerun.", file=sys.stderr)
        raise SystemExit(1) from exc

    finally:
        # Also discard the session if restoring its setting failed.
        connection.close()


if __name__ == "__main__":
    main()

# ruff: noqa: INP001
"""Convert existing MySQL tables and the database default to utf8mb4_0900_ai_ci.

Usage (with the application's environment):
    uv run --env-file .env python scripts/convert_collation.py --dry-run
    uv run --env-file .env python scripts/convert_collation.py

Only explicit, different db_collation declarations on third-party Django models
protect a table. Carbure models and tables without such declarations are converted.
Run with application writes stopped: MySQL schema changes are not transactional.
"""

import argparse
import os
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

COLLATION = "utf8mb4_0900_ai_ci"
WEB_ROOT = Path(__file__).resolve().parents[1] / "web"


def quote_identifier(name):
    return "`" + name.replace("`", "``") + "`"


def protected_library_tables(app_registry):
    """Protect entire tables when a library explicitly chooses another collation."""
    protected = set()
    for app in app_registry.get_app_configs():
        if Path(app.path).resolve().is_relative_to(WEB_ROOT):
            continue
        for model in app.get_models(include_auto_created=True):
            if any(getattr(field, "db_collation", None) not in (None, "", COLLATION) for field in model._meta.local_fields):
                protected.add(model._meta.db_table)
    return protected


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

    def validation_sql(self):
        """Check references using the equality rules they will have after conversion."""
        joins = []
        required = []
        for column in self.columns:
            source = f"child.{quote_identifier(column.source)}"
            target = f"parent.{quote_identifier(column.target)}"
            required.append(f"{source} IS NOT NULL")
            if column.source_collation is not None:
                source = f"CONVERT({source} USING utf8mb4) COLLATE {COLLATION}"
                target = f"CONVERT({target} USING utf8mb4) COLLATE {COLLATION}"
            joins.append(f"{source} = {target}")
        source_table = f"{quote_identifier(self.source_schema)}.{quote_identifier(self.source_table)}"
        target_table = f"{quote_identifier(self.target_schema)}.{quote_identifier(self.target_table)}"
        return (
            f"SELECT 1 FROM {source_table} child WHERE {' AND '.join(required)} "
            f"AND NOT EXISTS (SELECT 1 FROM {target_table} parent WHERE {' AND '.join(joins)}) LIMIT 1"
        )


@dataclass(frozen=True)
class ConversionPlan:
    database: str
    tables: tuple[str, ...]
    skipped: tuple[str, ...]
    change_database_default: bool
    foreign_keys: tuple[ForeignKey, ...]

    @property
    def table_statements(self):
        return tuple(
            f"ALTER TABLE {quote_identifier(table)} CONVERT TO CHARACTER SET utf8mb4 COLLATE {COLLATION};"
            for table in self.tables
        )

    @property
    def database_statement(self):
        return f"ALTER DATABASE {quote_identifier(self.database)} CHARACTER SET utf8mb4 COLLATE {COLLATION};"


def affected_foreign_keys(cursor, database, tables):
    """Read complete composite keys, including numeric columns, in either direction."""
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
    grouped = defaultdict(list)
    for name, schema, table, ref_schema, ref_table, column, ref_column, collation, ref_collation in cursor.fetchall():
        grouped[(name, schema, table, ref_schema, ref_table)].append(
            ForeignKeyColumn(column, ref_column, collation, ref_collation)
        )

    selected = {(database, table) for table in tables}
    affected = []
    for identity, columns in grouped.items():
        key = ForeignKey(*identity, tuple(columns))
        source_selected = (key.source_schema, key.source_table) in selected
        target_selected = (key.target_schema, key.target_table) in selected
        if not (source_selected or target_selected):
            continue
        changed = False
        for column in columns:
            if column.source_collation is None:
                continue
            source = COLLATION if source_selected else column.source_collation
            target = COLLATION if target_selected else column.target_collation
            if source != target:
                raise ValueError(
                    f"Foreign key {key.source_schema}.{key.source_table}.{key.name} would reference "
                    f"{key.target_schema}.{key.target_table} with an incompatible collation. "
                    "Resolve the protected or external table before converting."
                )
            changed |= (source, target) != (column.source_collation, column.target_collation)
        if changed:
            affected.append(key)
    return tuple(affected)


def validate_foreign_keys(cursor, foreign_keys):
    for key in foreign_keys:
        cursor.execute(key.validation_sql())
        if cursor.fetchone() is not None:
            raise ValueError(
                f"Foreign key {key.source_schema}.{key.source_table}.{key.name} has references "
                f"that do not match under {COLLATION}."
            )


def build_plan(connection, protected_tables):
    if connection.vendor != "mysql":
        raise ValueError("This script requires MySQL with utf8mb4_0900_ai_ci support.")
    if connection.in_atomic_block:
        raise ValueError("MySQL collation conversion cannot run inside a transaction.")

    with connection.cursor() as cursor:
        cursor.execute("SELECT 1 FROM information_schema.COLLATIONS WHERE COLLATION_NAME = %s", [COLLATION])
        if cursor.fetchone() is None:
            raise ValueError(f"This server does not support {COLLATION}.")
        cursor.execute(
            "SELECT SCHEMA_NAME, DEFAULT_COLLATION_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME = DATABASE()"
        )
        row = cursor.fetchone()
        if row is None:
            raise ValueError("Connect to the database to convert using DATABASE_URL.")
        database, default_collation = row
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
        foreign_keys = affected_foreign_keys(cursor, database, tables) if tables else ()
        # Changed Unicode equality can invalidate references even when both
        # columns receive the same collation. Check this before any schema change.
        validate_foreign_keys(cursor, foreign_keys)
        return ConversionPlan(database, tables, skipped, default_collation != COLLATION, foreign_keys)


def apply_plan(connection, plan):
    with connection.cursor() as cursor:
        original_checks = None
        try:
            if plan.foreign_keys:
                cursor.execute("SELECT @@SESSION.foreign_key_checks")
                original_checks = cursor.fetchone()[0]
                # Both ends of text foreign keys must be changed in one session.
                cursor.execute("SET SESSION foreign_key_checks = 0")
            for table, statement in zip(plan.tables, plan.table_statements):
                print(f"> Converting {table}...", flush=True)
                cursor.execute(statement)
            validate_foreign_keys(cursor, plan.foreign_keys)
        finally:
            if original_checks is not None:
                cursor.execute("SET SESSION foreign_key_checks = %s", [original_checks])
        if plan.change_database_default:
            print(f"> Setting database default to {COLLATION}...", flush=True)
            cursor.execute(plan.database_statement)


def convert_collation(connection, protected_tables, dry_run=False):
    plan = build_plan(connection, protected_tables)
    print(f"> Database: {plan.database}; target collation: {COLLATION}")
    for table in plan.skipped:
        print(f"> Skipping {table}: explicit third-party model collation.")
    if dry_run:
        for statement in plan.table_statements:
            print(statement)
        if plan.change_database_default:
            print(plan.database_statement)
    else:
        apply_plan(connection, plan)
    print(f"> {'Planned' if dry_run else 'Converted'} {len(plan.tables)} tables.")
    return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="Print planned SQL without modifying the database.")
    args = parser.parse_args()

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
        print("Schema changes already completed are not rolled back. Resolve the error and rerun.", file=sys.stderr)
        raise SystemExit(1) from exc
    finally:
        connection.close()


if __name__ == "__main__":
    main()

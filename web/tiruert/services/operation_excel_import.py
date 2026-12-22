from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from types import SimpleNamespace

from django.db import transaction
from rest_framework import serializers

from core.excel_importer import ExcelImporter, ExcelValidationError
from core.models import CarbureLot, Entity
from core.models.feedstock import Biocarburant
from tiruert.models import Operation, TiruertDebt
from tiruert.serializers.operation import OperationExcelRowSerializer, OperationImportResponseSerializer
from tiruert.services.debt import DebtService
from tiruert.services.declaration_period import DeclarationPeriodService
from tiruert.services.energy import avoided_emissions_tco2, energy_mj
from tiruert.services.operation import OperationService
from tiruert.services.operation_excel_template import get_tiruert_operator_queryset
from tiruert.services.teneur import GHG_REFERENCE_RED_II

# Columns added to the export template for display purposes only (not expected by the row serializer).
DISPLAY_ONLY_COLUMNS = [
    "credited_entity_name",
    "available_volume",
    "emission_rate_per_mj",
    "carbure_id",
    "feedstock",
    "avoided_emissions_tco2",
    "lot_pci_litre",
]

EXCEL_IMPORT_CONFIG = {"header_row": 1}

# Row numbering starts at 3: row 1 is the header, row 2 the hidden technical keys.
FIRST_DATA_ROW_NUMBER = 3


def _get_sector(biofuel: Biocarburant) -> str:
    return OperationService.define_sector(biofuel)


def _default_status(operation_type: str) -> str:
    default_status = {
        Operation.TENEUR: Operation.PENDING,
        Operation.TRANSFERT: Operation.DRAFT,
        Operation.DEBT_REPAYMENT: Operation.DRAFT,
    }
    return default_status.get(operation_type, Operation.DRAFT)


@dataclass
class OperationGroup:
    operation_type: str
    customs_category: str
    biofuel_id: int
    biofuel_code: str
    biofuel: Biocarburant
    sector: str
    credited_entity: Entity | None
    debited_entity: Entity
    row_numbers: list[int]
    lot_volumes: dict[int, float]
    debt_type: str | None = None
    lot_requests: list[dict] = field(default_factory=list)
    # DEBT_REPAYMENT only: the lots spread over the repaid debts, one operation per debt
    debt_splits: list[tuple[TiruertDebt, dict[int, float]]] = field(default_factory=list)

    @property
    def splits(self) -> list[tuple[TiruertDebt | None, dict[int, float]]]:
        """The operations to create for this group: (debt, lot volumes)."""
        return self.debt_splits or [(None, self.lot_volumes)]


class OperationExcelImportService:
    @staticmethod
    def _parse_rows(file) -> tuple[list[dict], list[int]]:
        """Parse the uploaded Excel file, keeping only rows with a requested volume."""
        parsed_data = ExcelImporter.parse(file, **EXCEL_IMPORT_CONFIG)

        rows = []
        row_numbers = []
        for row_number, row in enumerate(parsed_data, start=FIRST_DATA_ROW_NUMBER):
            if row.get("volume") in (None, ""):
                continue

            for column in DISPLAY_ONLY_COLUMNS:
                row.pop(column, None)

            rows.append(row)
            row_numbers.append(row_number)

        return rows, row_numbers

    @staticmethod
    def _extract_ids(rows: list[dict], field: str) -> set[int]:
        """
        Collect the distinct valid int ids for a field across rows (invalid values are ignored here;
        they get reported as validation errors later on).
        """
        ids = set()
        for row in rows:
            value = row.get(field)
            if value in (None, ""):
                continue
            try:
                ids.add(int(value))
            except (TypeError, ValueError):
                continue
        return ids

    @staticmethod
    def _build_lookup_caches(rows: list[dict]) -> dict:
        """
        Pre-fetch lots and credited entities referenced in the rows, to avoid one DB query
        per row when the row serializer resolves `lot_id`/`credited_entity` (many=True).
        """
        lot_ids = OperationExcelImportService._extract_ids(rows, "lot_id")
        entity_ids = OperationExcelImportService._extract_ids(rows, "credited_entity")
        biofuel_codes = {str(row["biofuel"]).strip() for row in rows if row.get("biofuel")}

        lot_cache = {lot.id: lot for lot in CarbureLot.objects.filter(id__in=lot_ids).select_related("biofuel", "feedstock")}
        credited_entity_cache = {entity.id: entity for entity in get_tiruert_operator_queryset().filter(id__in=entity_ids)}
        biofuel_cache = {biofuel.code: biofuel for biofuel in Biocarburant.objects.filter(code__in=biofuel_codes)}

        return {
            "lot_cache": lot_cache,
            "credited_entity_cache": credited_entity_cache,
            "biofuel_cache": biofuel_cache,
        }

    @staticmethod
    def _group_key(row: dict) -> tuple:
        credited_entity = row.get("credited_entity")
        return (
            row["operation_type"],
            row["customs_category"],
            row["biofuel"].id,
            credited_entity.id if credited_entity else None,
            row.get("debt_type"),
        )

    @staticmethod
    def _build_group_from_rows(key: tuple, rows: list[dict], debited_entity: Entity) -> OperationGroup:
        operation_type, customs_category, biofuel_id, _, debt_type = key
        first_row = rows[0]
        biofuel = first_row["biofuel"]

        lot_volumes: dict[int, Decimal] = defaultdict(Decimal)
        lot_requests = []
        row_numbers = []

        # If there are multiple rows for the same lot id, sum their volumes and keep track of row numbers.
        for row in rows:
            lot_id = row["lot_id"].id
            row_number = row["row_number"]

            lot_volumes[lot_id] += Decimal(str(row["volume"]))
            lot_requests.append({"id": lot_id, "volume": row["volume"]})
            row_numbers.append(row_number)

        return OperationGroup(
            operation_type=operation_type,
            customs_category=customs_category,
            biofuel_id=biofuel_id,
            biofuel_code=biofuel.code,
            biofuel=biofuel,
            sector=_get_sector(biofuel),
            credited_entity=first_row.get("credited_entity"),
            debited_entity=debited_entity,
            row_numbers=row_numbers,
            lot_volumes={lot_id: float(volume) for lot_id, volume in lot_volumes.items()},
            debt_type=debt_type,
            lot_requests=lot_requests,
        )

    @staticmethod
    def _build_groups(validated_rows: list[dict], row_numbers: list[int], debited_entity: Entity) -> list[OperationGroup]:
        """Group validated rows by operation type, debt type, category, biofuel and recipient."""
        grouped: dict[tuple, list[dict]] = defaultdict(list)

        for row_number, row in zip(row_numbers, validated_rows, strict=True):
            key = OperationExcelImportService._group_key(row)
            grouped[key].append({"row_number": row_number, **row})

        return [
            OperationExcelImportService._build_group_from_rows(key, rows, debited_entity) for key, rows in grouped.items()
        ]

    @staticmethod
    def _flatten_error_messages(exc: serializers.ValidationError) -> list[str]:
        """Extract the raw error message strings from a DRF ValidationError, ignoring field names."""

        def flatten(detail):
            if isinstance(detail, dict):
                return [message for value in detail.values() for message in flatten(value)]
            if isinstance(detail, list):
                return [message for value in detail for message in flatten(value)]
            return [str(detail)]

        return flatten(exc.detail)

    @staticmethod
    def _validate_group(group: OperationGroup, biofuel: Biocarburant, declaration_year) -> list[str]:
        """Run business checks for a single group. Returns the raw error messages, if any."""
        selected_lots = [{"id": lot_id, "volume": volume} for lot_id, volume in group.lot_volumes.items()]
        data = {
            "debited_entity": group.debited_entity,
            "biofuel": biofuel,
            "customs_category": group.customs_category,
            "type": group.operation_type,
            "renewable_energy_share": biofuel.renewable_energy_share,
        }
        request = SimpleNamespace(entity=group.debited_entity, GET={})

        try:
            OperationService.perform_checks_before_create(
                request=request,
                entity_id=group.debited_entity.id,
                selected_lots=selected_lots,
                data=data,
                declaration_year=declaration_year,
            )
        except serializers.ValidationError as exc:
            return OperationExcelImportService._flatten_error_messages(exc)

        return []

    @staticmethod
    def _validate_shared_lot_volumes(groups: list[OperationGroup]) -> list[str]:
        """
        Check that the combined volume requested for a lot across groups of different
        operation_type/credited_entity (e.g. a TENEUR group and a TRANSFERT group both using
        the same lots) doesn't exceed what's actually available. Each group is otherwise
        validated in isolation by `_validate_group`, which is unaware of sibling groups of the
        same import also drawing from the same lots.
        """
        combos: dict[tuple[int, str], list[OperationGroup]] = defaultdict(list)
        for group in groups:
            if not group.lot_volumes:
                continue

            combos[(group.biofuel_id, group.customs_category)].append(group)

        messages = []
        for (_biofuel_id, customs_category), combo_groups in combos.items():
            # A single group for this combo is already fully covered by `_validate_group`.
            if len(combo_groups) < 2:
                continue

            entries = [
                {
                    "biofuel": group.biofuel,
                    "customs_category": customs_category,
                    "debited_entity": group.debited_entity,
                    "selected_lots": [{"id": lot_id, "volume": volume} for lot_id, volume in group.lot_volumes.items()],
                }
                for group in combo_groups
            ]

            try:
                OperationService.bulk_check_volumes(entries)
            except serializers.ValidationError as exc:
                messages.extend(OperationExcelImportService._flatten_error_messages(exc))

        return messages

    @staticmethod
    def _validate_teneur_objectives(groups: list[OperationGroup], declaration_year: int) -> list[str]:
        """
        Check that the combined TENEUR operations of this import (possibly spanning several
        biofuels) don't exceed the capped objective for their customs category. Each TENEUR
        group is otherwise validated in isolation by `_validate_group`, which is unaware of
        sibling TENEUR groups of the same import contributing to the same customs category.
        """
        categories: dict[str, dict] = {}
        for group in groups:
            if group.operation_type != Operation.TENEUR or not group.lot_volumes:
                continue

            entry = categories.setdefault(
                group.customs_category, {"debited_entity": group.debited_entity, "entries": [], "groups": []}
            )
            entry["entries"].append(
                {
                    "customs_category": group.customs_category,
                    "biofuel": group.biofuel,
                    "renewable_energy_share": group.biofuel.renewable_energy_share,
                    "selected_lots": [{"id": lot_id, "volume": volume} for lot_id, volume in group.lot_volumes.items()],
                }
            )
            entry["groups"].append(group)

        messages = []
        for entry in categories.values():
            # A single TENEUR group for this category is already covered by `_validate_group`.
            if len(entry["groups"]) < 2:
                continue

            request = SimpleNamespace(entity=entry["debited_entity"], GET={})

            try:
                OperationService.bulk_check_objectives_compliance(
                    request, entry["debited_entity"].id, entry["entries"], declaration_year
                )
            except serializers.ValidationError as exc:
                messages.extend(OperationExcelImportService._flatten_error_messages(exc))

        return messages

    @staticmethod
    def _plan_debt_repayments(groups: list[OperationGroup]) -> list[str]:
        """
        Spread each DEBT_REPAYMENT group over the open debts of its biofuel and category.

        Must run first, inside the import transaction: it locks the debts, so the balances read afterwards are fresh.
        """
        messages = []
        if any(group.operation_type == Operation.DEBT_REPAYMENT for group in groups):
            OperationExcelImportService._lock_group_entities(groups)
        for group in groups:
            if group.operation_type != Operation.DEBT_REPAYMENT:
                continue

            lots = [{"id": lot_id, "volume": volume} for lot_id, volume in group.lot_volumes.items()]
            try:
                if group.debt_type == TiruertDebt.TCO2:
                    data = {
                        "debited_entity": group.debited_entity,
                        "biofuel": group.biofuel,
                        "customs_category": group.customs_category,
                    }
                    OperationService.check_volumes(lots, data)
                    group.debt_splits = DebtService.plan_tco2_repayment(data, group.lot_requests or lots)
                else:
                    group.debt_splits = DebtService.plan_volume_repayment(
                        group.debited_entity, group.biofuel, group.customs_category, lots
                    )
            except serializers.ValidationError as exc:
                messages.extend(OperationExcelImportService._flatten_error_messages(exc))

        return messages

    @staticmethod
    def _lock_group_entities(groups: list[OperationGroup]) -> None:
        entity_ids = {group.debited_entity.id for group in groups}
        entity_ids.update(group.credited_entity.id for group in groups if group.credited_entity)
        if entity_ids:
            DebtService.lock_entities(entity_ids)

    @staticmethod
    def _validate_groups(groups: list[OperationGroup], total_rows: int, declaration_year: int | None) -> None:
        messages = OperationExcelImportService._plan_debt_repayments(groups)
        for group in groups:
            has_missing_lot_biofuel = (
                group.operation_type == Operation.DEBT_REPAYMENT
                and group.debt_type == TiruertDebt.TCO2
                and any(
                    f"LOT_BIOFUEL_NOT_FOUND: {lot_id}" == message for lot_id in group.lot_volumes for message in messages
                )
            )
            # TCO2 planning already checked this group's available volume before checking the lot biofuel.
            if not group.lot_volumes or has_missing_lot_biofuel:
                continue

            messages.extend(OperationExcelImportService._validate_group(group, group.biofuel, declaration_year))

        messages.extend(OperationExcelImportService._validate_shared_lot_volumes(groups))
        messages.extend(OperationExcelImportService._validate_teneur_objectives(groups, declaration_year))

        if messages:
            raise ExcelValidationError([{"errors": {"validation": [message]}} for message in messages], total_rows)

    @staticmethod
    def _build_operation_data(group: OperationGroup, declaration_year: int, debt: TiruertDebt | None = None) -> dict:
        return {
            "debt": debt,
            "type": group.operation_type,
            "status": _default_status(group.operation_type),
            "customs_category": group.customs_category,
            "biofuel_id": group.biofuel_id,
            "credited_entity": group.credited_entity,
            "debited_entity": group.debited_entity,
            "renewable_energy_share": group.biofuel.renewable_energy_share,
            "declaration_year": declaration_year,
        }

    @staticmethod
    def _create_operation_for_group(
        group: OperationGroup,
        declaration_year: int,
        emissions_by_lot: dict[int, float],
        debt: TiruertDebt | None = None,
        lot_volumes: dict[int, float] | None = None,
    ) -> Operation:
        operation_data = OperationExcelImportService._build_operation_data(group, declaration_year, debt)
        details_data = OperationService.build_details_data(
            group.lot_volumes if lot_volumes is None else lot_volumes, emissions_by_lot
        )
        return OperationService.create_operation_with_details(operation_data, details_data)

    @staticmethod
    def _create_operations(groups: list[OperationGroup], declaration_year: int | None) -> list[Operation]:
        # Fetch emission rates for all lots across all groups in a single query rather than one query per group.
        all_lot_ids = [lot_id for group in groups for lot_id in group.lot_volumes]
        emissions_by_lot = OperationService.get_emission_rates_by_lot(all_lot_ids)

        with transaction.atomic():
            return [
                OperationExcelImportService._create_operation_for_group(
                    group, declaration_year, emissions_by_lot, debt, lot_volumes
                )
                for group in groups
                for debt, lot_volumes in group.splits
            ]

    @staticmethod
    def _group_to_dict(
        group: OperationGroup,
        operation: Operation | None = None,
        debt: TiruertDebt | None = None,
        lot_volumes: dict[int, float] | None = None,
        emissions_by_lot: dict[int, float] | None = None,
    ) -> dict:
        lot_volumes = group.lot_volumes if lot_volumes is None else lot_volumes
        avoided_emissions = None
        if group.operation_type == Operation.DEBT_REPAYMENT and emissions_by_lot is not None:
            avoided_emissions = float(
                sum(
                    (
                        avoided_emissions_tco2(
                            energy_mj(
                                Decimal(str(volume)),
                                Decimal(str(group.biofuel.pci_litre)),
                                Decimal(str(group.biofuel.renewable_energy_share)),
                            ),
                            Decimal(str(emissions_by_lot[lot_id])),
                            Decimal(str(GHG_REFERENCE_RED_II)),
                        )
                        for lot_id, volume in lot_volumes.items()
                    ),
                    Decimal(0),
                )
            )
        return {
            "operation_id": operation.id if operation else None,
            "status": operation.status if operation else _default_status(group.operation_type),
            "type": group.operation_type,
            "sector": group.sector,
            "customs_category": group.customs_category,
            "biofuel": group.biofuel_code,
            "debited_entity": {"id": group.debited_entity.id, "name": group.debited_entity.name},
            "credited_entity": (
                {"id": group.credited_entity.id, "name": group.credited_entity.name} if group.credited_entity else None
            ),
            "lot_count": len(lot_volumes),
            "total_volume": round(sum(lot_volumes.values()), 4),
            "avoided_emissions": avoided_emissions,
            "rows": group.row_numbers,
            "debt": {"id": debt.id, "lot": {"id": debt.lot_id, "carbure_id": debt.lot.carbure_id}} if debt else None,
            "debt_type": group.debt_type,
        }

    @staticmethod
    def _build_groups_data(groups: list[OperationGroup], operations: list[Operation] | None) -> list[dict]:
        """One entry per operation to create: `operations` follows the order of the groups and of their splits."""
        created = iter(operations or [])
        lot_ids = {
            lot_id
            for group in groups
            if group.operation_type == Operation.DEBT_REPAYMENT
            for _debt, lot_volumes in group.splits
            for lot_id in lot_volumes
        }
        emissions_by_lot = OperationService.get_emission_rates_by_lot(lot_ids) if lot_ids else {}

        return [
            OperationExcelImportService._group_to_dict(
                group, next(created) if operations else None, debt, lot_volumes, emissions_by_lot
            )
            for group in groups
            for debt, lot_volumes in group.splits
        ]

    @staticmethod
    def execute(file, mode: str, debited_entity: Entity) -> dict:
        declaration_year = DeclarationPeriodService.get_current_declaration_year()
        if declaration_year is None:
            raise serializers.ValidationError({"declaration_year": "Current declaration year is not set"})

        data, row_numbers = OperationExcelImportService._parse_rows(file)

        row_serializer = OperationExcelRowSerializer(
            data=data, many=True, context=OperationExcelImportService._build_lookup_caches(data)
        )
        try:
            ExcelImporter.validate_retrieved_data(row_serializer, EXCEL_IMPORT_CONFIG, len(data))
        except ExcelValidationError as exc:
            for error in exc.validation_errors:
                error["row"] = row_numbers[error["row"] - FIRST_DATA_ROW_NUMBER]
            raise

        groups = OperationExcelImportService._build_groups(row_serializer.validated_data, row_numbers, debited_entity)

        # One transaction from the debt locks to the creation: the validated repayment plan is the one persisted
        with transaction.atomic():
            if mode == "create":
                lot_ids = [lot_id for group in groups for lot_id in group.lot_volumes]
                OperationService.lock_lots_for_update(lot_ids)
                OperationExcelImportService._lock_group_entities(groups)
            OperationExcelImportService._validate_groups(groups, len(data), declaration_year)

            operations = (
                OperationExcelImportService._create_operations(groups, declaration_year) if mode == "create" else None
            )
            groups_data = OperationExcelImportService._build_groups_data(groups, operations)

        return OperationImportResponseSerializer({"mode": mode, "operations": groups_data}).data

import os
from decimal import ROUND_CEILING, Decimal
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock, patch

import xlsxwriter
from django.test import TestCase
from openpyxl import load_workbook
from rest_framework import serializers

from core.excel_importer import ExcelValidationError
from core.models import Biocarburant, Entity, MatierePremiere
from core.utils import truncate
from tiruert.models import Operation, OperationDetail, TiruertDebt
from tiruert.services.declaration_period import DeclarationPeriodService
from tiruert.services.operation_excel_import import OperationExcelImportService, OperationGroup, _default_status
from tiruert.services.operation_excel_template import (
    EXCEL_DEBT_REPAYMENT_TCO2,
    EXCEL_DEBT_REPAYMENT_VOLUME,
    create_operation_import_template,
)
from tiruert.tests.debt_utils import DebtTestMixin
from transactions.factories import CarbureLotFactory


class OperationExcelImportServiceHelpersTest(TestCase):
    def _make_biofuel(self, biofuel_id=1, code="ETH", pci_litre=10, renewable_energy_share=1):
        return SimpleNamespace(
            id=biofuel_id,
            code=code,
            pci_litre=pci_litre,
            renewable_energy_share=renewable_energy_share,
            compatible_essence=True,
            compatible_diesel=False,
        )

    def _make_lot(self, lot_id=1, category="CONV", biofuel=None):
        if biofuel is None:
            biofuel = self._make_biofuel()
        return SimpleNamespace(
            id=lot_id,
            feedstock=SimpleNamespace(category=category),
            biofuel=biofuel,
            biofuel_id=biofuel.id,
        )

    def _make_group(
        self,
        operation_type=Operation.TENEUR,
        customs_category="CONV",
        biofuel=None,
        credited_entity=None,
        debited_entity=None,
        lot_volumes=None,
        rows=None,
    ):
        if biofuel is None:
            biofuel = self._make_biofuel()
        if debited_entity is None:
            debited_entity = SimpleNamespace(id=10, name="Debited")
        if lot_volumes is None:
            lot_volumes = {1: 100.0}
        if rows is None:
            rows = [3]

        return OperationGroup(
            operation_type=operation_type,
            customs_category=customs_category,
            biofuel_id=biofuel.id,
            biofuel_code=biofuel.code,
            biofuel=biofuel,
            sector=Operation.ESSENCE,
            credited_entity=credited_entity,
            debited_entity=debited_entity,
            row_numbers=rows,
            lot_volumes=lot_volumes,
        )

    @patch("tiruert.services.operation_excel_import.ExcelImporter.parse")
    def test_parse_rows_filters_empty_volume_and_drops_display_columns(self, mock_parse):
        """Should keep only rows with a volume and strip display-only columns before validation."""
        mock_parse.return_value = [
            {
                "lot_id": 1,
                "volume": 100,
                "carbure_id": "CARB-1",
                "feedstock": "X",
                "biofuel": "ETH",
                "customs_category": "CONV",
                "available_volume": 200,
                "emission_rate_per_mj": 9.8,
                "avoided_emissions_tco2": 999,
                "lot_pci_litre": 999,
                "credited_entity_name": "A",
                "operation_type": "TENEUR",
            },
            {"lot_id": 2, "volume": None, "operation_type": "TENEUR"},
            {"lot_id": 3, "volume": "", "operation_type": "TRANSFERT"},
        ]

        rows, row_numbers = OperationExcelImportService._parse_rows(Mock())

        self.assertEqual(len(rows), 1)
        self.assertEqual(row_numbers, [3])
        self.assertEqual(rows[0]["lot_id"], 1)
        self.assertEqual(rows[0]["operation_type"], "TENEUR")
        self.assertNotIn("carbure_id", rows[0])
        self.assertNotIn("feedstock", rows[0])
        self.assertNotIn("credited_entity_name", rows[0])
        self.assertNotIn("avoided_emissions_tco2", rows[0])
        self.assertNotIn("lot_pci_litre", rows[0])

    def test_extract_ids_keeps_unique_valid_integers(self):
        """Should return a deduplicated set of valid integer ids and ignore invalid values."""
        rows = [
            {"lot_id": "1"},
            {"lot_id": 2},
            {"lot_id": "2"},
            {"lot_id": None},
            {"lot_id": ""},
            {"lot_id": "bad"},
        ]

        ids = OperationExcelImportService._extract_ids(rows, "lot_id")

        self.assertEqual(ids, {1, 2})

    def test_build_groups_aggregates_same_lot_and_sets_excel_row_numbers(self):
        """Should aggregate duplicate lot lines in one group and keep original Excel row numbers."""
        biofuel = self._make_biofuel(1, "ETH")
        lot = self._make_lot(10, "CONV", biofuel)
        credited = SimpleNamespace(id=5, name="Credited")
        debited = SimpleNamespace(id=7, name="Debited")

        validated_rows = [
            {
                "operation_type": Operation.TRANSFERT,
                "lot_id": lot,
                "credited_entity": credited,
                "volume": volume,
                "biofuel": biofuel,
                "customs_category": "CONV",
            }
            for volume in (40.0, 60.0)
        ]

        groups = OperationExcelImportService._build_groups(validated_rows, [3, 4], debited)

        self.assertEqual(len(groups), 1)
        group = groups[0]
        self.assertEqual(group.row_numbers, [3, 4])
        self.assertEqual(group.lot_volumes, {10: 100.0})

    def test_build_groups_uses_biofuel_and_customs_category_of_the_row(self):
        """Should group by the biofuel/category booked in the ledger (template columns), not by the lot's own."""
        lot_biofuel = self._make_biofuel(1, "EMHV")
        ledger_biofuel = self._make_biofuel(2, "EMAG")
        lot = self._make_lot(10, "CONV", lot_biofuel)
        debited = SimpleNamespace(id=7, name="Debited")

        validated_rows = [
            {
                "operation_type": Operation.TENEUR,
                "lot_id": lot,
                "credited_entity": None,
                "volume": 40.0,
                "biofuel": ledger_biofuel,
                "customs_category": "ANN-IX-B",
            },
        ]

        (group,) = OperationExcelImportService._build_groups(validated_rows, [3], debited)

        self.assertEqual(group.biofuel, ledger_biofuel)
        self.assertEqual(group.biofuel_id, 2)
        self.assertEqual(group.biofuel_code, "EMAG")
        self.assertEqual(group.customs_category, "ANN-IX-B")

    @patch("tiruert.services.operation_excel_import.OperationService.bulk_check_volumes")
    def test_validate_shared_lot_volumes_calls_bulk_check_for_multi_groups_only(self, mock_bulk_check_volumes):
        """Should run shared-volume validation only when at least two groups share the same biofuel/category."""
        debited = SimpleNamespace(id=1, name="Debited")
        same_biofuel = self._make_biofuel(1, "ETH")
        other_biofuel = self._make_biofuel(2, "EMAG")

        groups = [
            self._make_group(Operation.TENEUR, "CONV", same_biofuel, debited_entity=debited, lot_volumes={1: 10.0}),
            self._make_group(Operation.TRANSFERT, "CONV", same_biofuel, debited_entity=debited, lot_volumes={1: 5.0}),
            self._make_group(Operation.TENEUR, "ANN-IX-A", other_biofuel, debited_entity=debited, lot_volumes={2: 5.0}),
        ]

        messages = OperationExcelImportService._validate_shared_lot_volumes(groups)

        self.assertEqual(messages, [])
        mock_bulk_check_volumes.assert_called_once()
        (entries,) = mock_bulk_check_volumes.call_args.args
        self.assertEqual(len(entries), 2)

    @patch("tiruert.services.operation_excel_import.OperationService.bulk_check_volumes")
    def test_validate_shared_lot_volumes_does_not_call_bulk_check_without_shared_combo(self, mock_bulk_check_volumes):
        """Should not run shared-volume validation when each biofuel/category combo has a single group."""
        debited = SimpleNamespace(id=1, name="Debited")
        biofuel_eth = self._make_biofuel(1, "ETH")
        biofuel_emag = self._make_biofuel(2, "EMAG")

        groups = [
            self._make_group(Operation.TENEUR, "CONV", biofuel_eth, debited_entity=debited, lot_volumes={1: 10.0}),
            self._make_group(Operation.TRANSFERT, "ANN-IX-A", biofuel_eth, debited_entity=debited, lot_volumes={2: 5.0}),
            self._make_group(Operation.TENEUR, "CONV", biofuel_emag, debited_entity=debited, lot_volumes={3: 5.0}),
        ]

        messages = OperationExcelImportService._validate_shared_lot_volumes(groups)

        self.assertEqual(messages, [])
        mock_bulk_check_volumes.assert_not_called()

    @patch("tiruert.services.operation_excel_import.OperationService.bulk_check_volumes")
    def test_validate_shared_lot_volumes_flattens_validation_errors(self, mock_bulk_check_volumes):
        """Should flatten DRF validation errors from shared-volume checks into plain message strings."""
        debited = SimpleNamespace(id=1, name="Debited")
        biofuel = self._make_biofuel(1, "ETH")
        groups = [
            self._make_group(Operation.TENEUR, "CONV", biofuel, debited_entity=debited, lot_volumes={1: 10.0}),
            self._make_group(Operation.TRANSFERT, "CONV", biofuel, debited_entity=debited, lot_volumes={1: 5.0}),
        ]
        mock_bulk_check_volumes.side_effect = serializers.ValidationError({"volume": ["too much"]})

        messages = OperationExcelImportService._validate_shared_lot_volumes(groups)

        self.assertEqual(messages, ["too much"])

    @patch("tiruert.services.operation_excel_import.OperationService.bulk_check_objectives_compliance")
    def test_validate_teneur_objectives_aggregates_by_category(self, mock_bulk_check_objectives):
        """Should aggregate TENEUR objective checks by customs category across groups."""
        debited = SimpleNamespace(id=1, name="Debited")
        biofuel_eth = self._make_biofuel(1, "ETH", 10)
        biofuel_emag = self._make_biofuel(2, "EMAG", 20)

        groups = [
            self._make_group(Operation.TENEUR, "CONV", biofuel_eth, debited_entity=debited, lot_volumes={1: 10.0}),
            self._make_group(Operation.TENEUR, "CONV", biofuel_emag, debited_entity=debited, lot_volumes={2: 5.0}),
            self._make_group(Operation.TRANSFERT, "CONV", biofuel_eth, debited_entity=debited, lot_volumes={3: 5.0}),
        ]

        messages = OperationExcelImportService._validate_teneur_objectives(groups, 2026)

        self.assertEqual(messages, [])
        mock_bulk_check_objectives.assert_called_once()
        request, entity_id, entries, declaration_year = mock_bulk_check_objectives.call_args.args
        self.assertEqual(request.entity, debited)
        self.assertEqual(entity_id, 1)
        self.assertEqual(declaration_year, 2026)
        self.assertEqual(len(entries), 2)

    @patch("tiruert.services.operation_excel_import.OperationService.bulk_check_objectives_compliance")
    def test_validate_teneur_objectives_does_not_call_bulk_for_single_group(self, mock_bulk_check_objectives):
        """Should skip bulk objective validation when a category has only one TENEUR group."""
        debited = SimpleNamespace(id=1, name="Debited")
        biofuel_eth = self._make_biofuel(1, "ETH", 10)

        groups = [
            self._make_group(Operation.TENEUR, "CONV", biofuel_eth, debited_entity=debited, lot_volumes={1: 10.0}),
            self._make_group(Operation.TRANSFERT, "CONV", biofuel_eth, debited_entity=debited, lot_volumes={2: 5.0}),
        ]

        messages = OperationExcelImportService._validate_teneur_objectives(groups, 2026)

        self.assertEqual(messages, [])
        mock_bulk_check_objectives.assert_not_called()

    @patch("tiruert.services.operation_excel_import.OperationService.bulk_check_objectives_compliance")
    def test_validate_teneur_objectives_flattens_validation_errors(self, mock_bulk_check_objectives):
        """Should flatten DRF validation errors returned by bulk objective validation."""
        debited = SimpleNamespace(id=1, name="Debited")
        biofuel_eth = self._make_biofuel(1, "ETH", 10)
        biofuel_emag = self._make_biofuel(2, "EMAG", 20)

        groups = [
            self._make_group(Operation.TENEUR, "CONV", biofuel_eth, debited_entity=debited, lot_volumes={1: 10.0}),
            self._make_group(Operation.TENEUR, "CONV", biofuel_emag, debited_entity=debited, lot_volumes={2: 5.0}),
        ]
        mock_bulk_check_objectives.side_effect = serializers.ValidationError({"teneur": ["objective exceeded"]})

        messages = OperationExcelImportService._validate_teneur_objectives(groups, 2026)

        self.assertEqual(messages, ["objective exceeded"])

    @patch("tiruert.services.operation_excel_import.OperationService.perform_checks_before_create")
    def test_validate_group_calls_service_with_expected_arguments(self, mock_perform_checks):
        """Should pass normalized payload and request context to perform_checks_before_create."""
        debited = SimpleNamespace(id=42, name="Debited")
        biofuel = self._make_biofuel(1, "ETH", 10, renewable_energy_share=0.5)
        group = self._make_group(
            operation_type=Operation.TRANSFERT,
            customs_category="CONV",
            biofuel=biofuel,
            debited_entity=debited,
            lot_volumes={10: 40.0, 11: 60.0},
        )

        messages = OperationExcelImportService._validate_group(group, biofuel, 2026)

        self.assertEqual(messages, [])
        mock_perform_checks.assert_called_once()
        call_kwargs = mock_perform_checks.call_args.kwargs

        self.assertEqual(call_kwargs["entity_id"], 42)
        self.assertEqual(call_kwargs["declaration_year"], 2026)
        self.assertEqual(call_kwargs["data"]["type"], Operation.TRANSFERT)
        self.assertEqual(call_kwargs["data"]["customs_category"], "CONV")
        self.assertEqual(call_kwargs["data"]["biofuel"], biofuel)
        self.assertEqual(call_kwargs["data"]["renewable_energy_share"], 0.5)
        self.assertEqual(call_kwargs["data"]["debited_entity"], debited)
        self.assertEqual(call_kwargs["request"].entity, debited)
        self.assertEqual(call_kwargs["request"].GET, {})
        self.assertEqual(
            sorted(call_kwargs["selected_lots"], key=lambda x: x["id"]),
            [{"id": 10, "volume": 40.0}, {"id": 11, "volume": 60.0}],
        )

    @patch("tiruert.services.operation_excel_import.OperationExcelImportService._validate_teneur_objectives")
    @patch("tiruert.services.operation_excel_import.OperationExcelImportService._validate_shared_lot_volumes")
    @patch("tiruert.services.operation_excel_import.OperationExcelImportService._validate_group")
    def test_validate_groups_raises_excel_validation_error_when_any_message(
        self, mock_validate_group, mock_validate_shared_lot, mock_validate_teneur
    ):
        """Should raise ExcelValidationError when any group-level or aggregate validation returns messages."""
        group = self._make_group(lot_volumes={1: 10.0})
        mock_validate_group.return_value = ["e1"]
        mock_validate_shared_lot.return_value = ["e2"]
        mock_validate_teneur.return_value = []

        with self.assertRaises(ExcelValidationError) as context:
            OperationExcelImportService._validate_groups([group], total_rows=4, declaration_year=2026)

        self.assertEqual(context.exception.total_rows_processed, 4)
        self.assertEqual(
            context.exception.validation_errors,
            [
                {"errors": {"validation": ["e1"]}},
                {"errors": {"validation": ["e2"]}},
            ],
        )

    def test_validate_groups_keeps_validating_other_groups_when_tco2_lot_has_no_biofuel(self):
        """A missing lot biofuel skips only the repeated group check, not aggregate volume validation."""
        tco2_group = self._make_group(
            operation_type=Operation.DEBT_REPAYMENT,
            lot_volumes={1: 10.0},
        )
        tco2_group.debt_type = TiruertDebt.TCO2
        other_group = self._make_group(operation_type=Operation.TRANSFERT, lot_volumes={2: 5.0})

        with (
            patch(
                "tiruert.services.operation_excel_import.OperationExcelImportService._plan_debt_repayments",
                return_value=["LOT_BIOFUEL_NOT_FOUND: 1"],
            ),
            patch(
                "tiruert.services.operation_excel_import.OperationExcelImportService._validate_group",
                return_value=[],
            ) as mock_validate_group,
            patch(
                "tiruert.services.operation_excel_import.OperationExcelImportService._validate_shared_lot_volumes",
                return_value=[],
            ) as mock_validate_shared_lot_volumes,
            patch(
                "tiruert.services.operation_excel_import.OperationExcelImportService._validate_teneur_objectives",
                return_value=[],
            ) as mock_validate_teneur_objectives,
        ):
            with self.assertRaises(ExcelValidationError) as context:
                OperationExcelImportService._validate_groups([tco2_group, other_group], total_rows=2, declaration_year=2026)

        self.assertEqual(mock_validate_group.call_count, 1)
        mock_validate_group.assert_called_once_with(other_group, other_group.biofuel, 2026)
        mock_validate_shared_lot_volumes.assert_called_once_with([tco2_group, other_group])
        mock_validate_teneur_objectives.assert_called_once_with([tco2_group, other_group], 2026)
        self.assertEqual(
            context.exception.validation_errors,
            [{"errors": {"validation": ["LOT_BIOFUEL_NOT_FOUND: 1"]}}],
        )

    def test_group_to_dict_uses_existing_operation_data(self):
        """Should serialize a group using existing operation metadata when an operation instance is provided."""
        debited = SimpleNamespace(id=1, name="Debited")
        credited = SimpleNamespace(id=2, name="Credited")
        group = self._make_group(
            operation_type=Operation.TRANSFERT,
            credited_entity=credited,
            debited_entity=debited,
            lot_volumes={1: 10.0, 2: 5.0},
            rows=[3, 4],
        )
        operation = SimpleNamespace(id=88, status=Operation.DRAFT)

        payload = OperationExcelImportService._group_to_dict(group, operation)

        self.assertEqual(payload["operation_id"], 88)
        self.assertEqual(payload["status"], Operation.DRAFT)
        self.assertEqual(payload["lot_count"], 2)
        self.assertEqual(payload["total_volume"], 15.0)
        self.assertIsNone(payload["avoided_emissions"])

    @patch("tiruert.services.operation_excel_import.OperationService.get_emission_rates_by_lot")
    def test_non_repayment_preview_has_no_emissions_lookup(self, mock_rates):
        """Non-repayment operations report null without fetching rates used only for debt previews."""
        groups = [self._make_group(operation_type=Operation.TENEUR), self._make_group(operation_type=Operation.TRANSFERT)]

        entries = OperationExcelImportService._build_groups_data(groups, None)

        self.assertTrue(all(entry["avoided_emissions"] is None for entry in entries))
        mock_rates.assert_not_called()

    def test_default_status_returns_expected_value_by_operation_type(self):
        """Should return PENDING for TENEUR and DRAFT for TRANSFERT or unknown operation types."""
        self.assertEqual(_default_status(Operation.TENEUR), Operation.PENDING)
        self.assertEqual(_default_status(Operation.TRANSFERT), Operation.DRAFT)
        self.assertEqual(_default_status(Operation.DEBT_REPAYMENT), Operation.DRAFT)
        self.assertEqual(_default_status("UNKNOWN"), Operation.DRAFT)


class OperationExcelImportServiceExecuteTest(TestCase):
    @patch("tiruert.services.operation_excel_import.OperationImportResponseSerializer")
    @patch("tiruert.services.operation_excel_import.OperationExcelImportService._build_groups_data")
    @patch("tiruert.services.operation_excel_import.OperationExcelImportService._create_operations")
    @patch("tiruert.services.operation_excel_import.OperationExcelImportService._validate_groups")
    @patch("tiruert.services.operation_excel_import.DeclarationPeriodService.get_current_declaration_year")
    @patch("tiruert.services.operation_excel_import.OperationExcelImportService._build_groups")
    @patch("tiruert.services.operation_excel_import.ExcelImporter.validate_retrieved_data")
    @patch("tiruert.services.operation_excel_import.OperationExcelImportService._build_lookup_caches")
    @patch("tiruert.services.operation_excel_import.OperationExcelRowSerializer")
    @patch("tiruert.services.operation_excel_import.OperationExcelImportService._parse_rows")
    def test_execute_validate_mode_does_not_create_operations(
        self,
        mock_parse_rows,
        mock_row_serializer_cls,
        mock_build_lookup_caches,
        mock_validate_retrieved_data,
        mock_build_groups,
        mock_get_current_declaration_year,
        mock_validate_groups,
        mock_create_operations,
        mock_build_groups_data,
        mock_response_serializer,
    ):
        """Should validate rows and build response in validate mode without creating operations."""
        debited = SimpleNamespace(id=1, name="Debited")
        parsed_rows = [{"lot_id": 1, "volume": 100, "operation_type": Operation.TENEUR}]
        mock_parse_rows.return_value = parsed_rows, [3]

        mock_row_serializer = Mock()
        mock_row_serializer.validated_data = [{"ok": True}]
        mock_row_serializer_cls.return_value = mock_row_serializer
        mock_build_lookup_caches.return_value = {"lot_cache": {}, "credited_entity_cache": {}}
        mock_validate_retrieved_data.return_value = mock_row_serializer
        mock_build_groups.return_value = [Mock()]
        mock_get_current_declaration_year.return_value = 2026
        mock_build_groups_data.return_value = [{"x": 1}]
        mock_response_serializer.side_effect = lambda payload: SimpleNamespace(data=payload)

        result = OperationExcelImportService.execute(Mock(), "validate", debited)

        mock_create_operations.assert_not_called()
        mock_validate_groups.assert_called_once_with(mock_build_groups.return_value, 1, 2026)
        self.assertEqual(result, {"mode": "validate", "operations": [{"x": 1}]})

    @patch("tiruert.services.operation_excel_import.OperationImportResponseSerializer")
    @patch("tiruert.services.operation_excel_import.OperationExcelImportService._build_groups_data")
    @patch("tiruert.services.operation_excel_import.OperationExcelImportService._create_operations")
    @patch("tiruert.services.operation_excel_import.OperationExcelImportService._validate_groups")
    @patch("tiruert.services.operation_excel_import.DeclarationPeriodService.get_current_declaration_year")
    @patch("tiruert.services.operation_excel_import.OperationExcelImportService._build_groups")
    @patch("tiruert.services.operation_excel_import.ExcelImporter.validate_retrieved_data")
    @patch("tiruert.services.operation_excel_import.OperationExcelImportService._build_lookup_caches")
    @patch("tiruert.services.operation_excel_import.OperationExcelRowSerializer")
    @patch("tiruert.services.operation_excel_import.OperationExcelImportService._parse_rows")
    @patch("tiruert.services.operation_excel_import.OperationExcelImportService._lock_group_entities")
    @patch("tiruert.services.operation_excel_import.OperationService.lock_lots_for_update")
    def test_execute_create_mode_creates_operations(
        self,
        mock_lock_lots,
        mock_lock_entities,
        mock_parse_rows,
        mock_row_serializer_cls,
        mock_build_lookup_caches,
        mock_validate_retrieved_data,
        mock_build_groups,
        mock_get_current_declaration_year,
        mock_validate_groups,
        mock_create_operations,
        mock_build_groups_data,
        mock_response_serializer,
    ):
        """Should create operations and include created operation data in create mode response."""
        calls = []
        mock_lock_lots.side_effect = lambda lot_ids: calls.append(("lock_lots", lot_ids))
        mock_lock_entities.side_effect = lambda groups: calls.append("lock_entities")
        mock_validate_groups.side_effect = lambda *args: calls.append("validate")
        debited = SimpleNamespace(id=1, name="Debited")
        parsed_rows = [{"lot_id": 1, "volume": 100, "operation_type": Operation.TENEUR}]
        mock_parse_rows.return_value = parsed_rows, [3]

        mock_row_serializer = Mock()
        mock_row_serializer.validated_data = [{"ok": True}]
        mock_row_serializer_cls.return_value = mock_row_serializer
        mock_build_lookup_caches.return_value = {"lot_cache": {}, "credited_entity_cache": {}}
        mock_validate_retrieved_data.return_value = mock_row_serializer
        groups = [SimpleNamespace(lot_volumes={1: 100})]
        mock_build_groups.return_value = groups
        mock_get_current_declaration_year.return_value = 2026
        operations = [Mock()]
        mock_create_operations.return_value = operations
        mock_build_groups_data.return_value = [{"created": True}]
        mock_response_serializer.side_effect = lambda payload: SimpleNamespace(data=payload)

        result = OperationExcelImportService.execute(Mock(), "create", debited)

        self.assertEqual(calls, [("lock_lots", [1]), "lock_entities", "validate"])
        mock_create_operations.assert_called_once_with(groups, 2026)
        mock_build_groups_data.assert_called_once_with(groups, operations)
        self.assertEqual(result, {"mode": "create", "operations": [{"created": True}]})


class OperationExcelImportServiceCreateOperationsTest(TestCase):
    @patch("tiruert.services.operation_excel_import.OperationService.create_operation_with_details")
    @patch("tiruert.services.operation_excel_import.OperationService.build_details_data")
    def test_create_operation_for_group_passes_renewable_share_to_operation_payload(
        self, mock_build_details_data, mock_create_operation_with_details
    ):
        """Should propagate biofuel renewable_energy_share into operation creation payload."""
        debited = SimpleNamespace(id=1, name="Debited")
        credited = SimpleNamespace(id=2, name="Credited")
        biofuel = SimpleNamespace(
            id=1,
            code="ETH",
            pci_litre=10,
            renewable_energy_share=0.63,
            compatible_essence=True,
            compatible_diesel=False,
        )
        group = OperationGroup(
            operation_type=Operation.TRANSFERT,
            customs_category="CONV",
            biofuel_id=1,
            biofuel_code="ETH",
            biofuel=biofuel,
            sector=Operation.ESSENCE,
            credited_entity=credited,
            debited_entity=debited,
            row_numbers=[3],
            lot_volumes={10: 20.0},
        )

        mock_build_details_data.return_value = [{"lot_id": 10, "volume": 20.0}]
        mock_created_operation = Mock(id=101)
        mock_create_operation_with_details.return_value = mock_created_operation

        result = OperationExcelImportService._create_operation_for_group(
            group,
            declaration_year=2026,
            emissions_by_lot={10: 1.1},
        )

        self.assertEqual(result, mock_created_operation)
        mock_build_details_data.assert_called_once_with({10: 20.0}, {10: 1.1})
        mock_create_operation_with_details.assert_called_once()
        operation_data, details_data = mock_create_operation_with_details.call_args.args
        self.assertEqual(operation_data["renewable_energy_share"], 0.63)
        self.assertEqual(details_data, [{"lot_id": 10, "volume": 20.0}])

    @patch("tiruert.services.operation_excel_import.OperationExcelImportService._create_operation_for_group")
    @patch("tiruert.services.operation_excel_import.OperationService.get_emission_rates_by_lot")
    def test_create_operations_aggregates_all_lot_ids_for_emissions_lookup(
        self, mock_get_emission_rates_by_lot, mock_create_operation_for_group
    ):
        """Should fetch emission rates once with all lot ids collected across groups."""
        debited = SimpleNamespace(id=1, name="Debited")
        biofuel = SimpleNamespace(
            id=1,
            code="ETH",
            pci_litre=10,
            compatible_essence=True,
            compatible_diesel=False,
        )

        group_one = OperationGroup(
            operation_type=Operation.TENEUR,
            customs_category="CONV",
            biofuel_id=1,
            biofuel_code="ETH",
            biofuel=biofuel,
            sector=Operation.ESSENCE,
            credited_entity=None,
            debited_entity=debited,
            row_numbers=[3],
            lot_volumes={10: 20.0, 11: 30.0},
        )
        group_two = OperationGroup(
            operation_type=Operation.TRANSFERT,
            customs_category="CONV",
            biofuel_id=1,
            biofuel_code="ETH",
            biofuel=biofuel,
            sector=Operation.ESSENCE,
            credited_entity=SimpleNamespace(id=2, name="Credited"),
            debited_entity=debited,
            row_numbers=[4],
            lot_volumes={12: 15.0},
        )

        mock_get_emission_rates_by_lot.return_value = {10: 1.1, 11: 2.2, 12: 3.3}
        mock_create_operation_for_group.side_effect = [Mock(id=101), Mock(id=102)]

        operations = OperationExcelImportService._create_operations([group_one, group_two], 2026)

        mock_get_emission_rates_by_lot.assert_called_once_with([10, 11, 12])
        self.assertEqual(mock_create_operation_for_group.call_count, 2)
        self.assertEqual(len(operations), 2)


class OperationExcelImportServiceDebtRepaymentTest(DebtTestMixin, TestCase):
    def _row(self, lot, volume, **extra):
        return {
            "lot_id": lot.id,
            "volume": volume,
            "operation_type": EXCEL_DEBT_REPAYMENT_VOLUME,
            "biofuel": "EMAG",
            "customs_category": MatierePremiere.CONV,
            **extra,
        }

    def _execute(self, rows, mode="create"):
        with patch("tiruert.services.operation_excel_import.ExcelImporter.parse", return_value=rows):
            return OperationExcelImportService.execute(Mock(), mode, self.entity)

    def _validation_messages(self, rows):
        with self.assertRaises(ExcelValidationError) as context:
            self._execute(rows)
        return [message for error in context.exception.validation_errors for message in error["errors"]["validation"]]

    def _excel_file(self, rows_by_number):
        file = BytesIO()
        with xlsxwriter.Workbook(file, {"in_memory": True}) as workbook:
            sheet = workbook.add_worksheet()
            keys = list(next(iter(rows_by_number.values())))
            for col, key in enumerate(keys):
                sheet.write(0, col, key)
                sheet.write(1, col, key)
                for row_number, row in rows_by_number.items():
                    if row.get(key) is not None:
                        sheet.write(row_number - 1, col, row[key])
        file.seek(0)
        return file

    def test_excel_errors_keep_original_row_numbers_after_filtering(self):
        lot = self.create_lot(1000)
        rows = {
            3: self._row(lot, None),
            5: self._row(lot, 10),
            20: self._row(lot, 10, operation_type=None),
            23: self._row(lot, 10, operation_type="INVALID"),
        }

        for mode in ("validate", "create"):
            with self.subTest(mode=mode), self.assertRaises(ExcelValidationError) as context:
                OperationExcelImportService.execute(self._excel_file(rows), mode, self.entity)
            self.assertEqual([error["row"] for error in context.exception.validation_errors], [20, 23])
            self.assertTrue(all("operation_type" in error["errors"] for error in context.exception.validation_errors))
            self.assertEqual(context.exception.total_rows_processed, 3)

    def test_excel_group_rows_keep_original_row_numbers_after_filtering(self):
        lot = self.create_lot(1000)
        self.create_debt(lot, 300)
        rows = {
            3: self._row(lot, None),
            5: self._row(lot, 10),
            12: self._row(lot, None),
            20: self._row(lot, 20),
        }

        for mode in ("validate", "create"):
            with self.subTest(mode=mode):
                result = OperationExcelImportService.execute(self._excel_file(rows), mode, self.entity)
                self.assertEqual(result["operations"][0]["rows"], [5, 20])

    def test_creates_a_draft_repayment_linked_to_the_debt(self):
        """Should create a DRAFT DEBT_REPAYMENT carrying the debt, which reserves its volume."""
        lot = self.create_lot(1000)
        debt = self.create_debt(lot, 300)

        result = self._execute([self._row(lot, 200)])

        (entry,) = result["operations"]
        operation = Operation.objects.get(id=entry["operation_id"])
        self.assertEqual(operation.type, Operation.DEBT_REPAYMENT)
        self.assertEqual(operation.status, Operation.DRAFT)
        self.assertEqual(operation.debt_id, debt.id)
        self.assertEqual(operation.debited_entity, self.entity)
        self.assertEqual(entry["debt"], {"id": debt.id, "lot": {"id": lot.id, "carbure_id": lot.carbure_id}})
        self.assertEqual(entry["debt_type"], TiruertDebt.VOLUME)
        self.assertEqual(self.remaining(debt), 100)

    def test_validate_mode_previews_the_repayment_without_writing(self):
        """Should report the targeted debt in validate mode and leave the debt untouched."""
        lot = self.create_lot(1000)
        debt = self.create_debt(lot, 300)

        result = self._execute([self._row(lot, 200)], mode="validate")

        (entry,) = result["operations"]
        self.assertIsNone(entry["operation_id"])
        self.assertEqual(entry["debt"]["id"], debt.id)
        self.assertEqual(entry["debt_type"], TiruertDebt.VOLUME)
        self.assertEqual(entry["total_volume"], 200)
        self.assertFalse(Operation.objects.filter(type=Operation.DEBT_REPAYMENT).exists())
        self.assertEqual(self.remaining(debt), 300)

    def test_spreads_the_volume_over_several_debts_oldest_first(self):
        """Should create one operation per repaid debt and split a lot between two debts."""
        lot_a = self.create_lot(1000)
        lot_b = self.create_lot(500)
        debt_1 = self.create_debt(lot_a, 300)
        debt_2 = self.create_debt(lot_a, 200)

        result = self._execute([self._row(lot_a, 250), self._row(lot_b, 250)])

        first, second = result["operations"]
        self.assertEqual([first["debt"]["id"], second["debt"]["id"]], [debt_1.id, debt_2.id])
        self.assertEqual([first["lot_count"], second["lot_count"]], [2, 1])
        self.assertEqual([first["total_volume"], second["total_volume"]], [300, 200])
        self.assertEqual(Operation.objects.get(id=first["operation_id"]).debt_id, debt_1.id)
        self.assertEqual(Operation.objects.get(id=second["operation_id"]).debt_id, debt_2.id)
        self.assertEqual(self.remaining(debt_1), 0)
        self.assertEqual(self.remaining(debt_2), 0)

    def test_repayment_emissions_follow_allocated_lots_and_effective_rates(self):
        """Each FIFO split reports its own lots' emissions, matching the persisted details."""
        lot_a = self.create_lot(1000)
        lot_b = self.create_lot(500)
        OperationDetail.objects.filter(lot=lot_b).update(emission_rate_per_mj=35, emission_rate_per_mj_delta=5)
        first = self.create_debt(lot_a, 300)
        second = self.create_debt(lot_a, 200)
        rows = [self._row(lot_a, 250, avoided_emissions=99999), self._row(lot_b, 250)]
        coefficient = self.biofuel.pci_litre * self.biofuel.renewable_energy_share / 1_000_000
        expected = [(250 * 81.5 + 50 * 54) * coefficient, 200 * 54 * coefficient]

        preview = self._execute(rows, mode="validate")["operations"]

        self.assertEqual([entry["debt"]["id"] for entry in preview], [first.id, second.id])
        self.assertEqual([entry["lot_count"] for entry in preview], [2, 1])
        for entry, emissions in zip(preview, expected):
            self.assertAlmostEqual(entry["avoided_emissions"], truncate(emissions))
            self.assertGreater(entry["avoided_emissions"], 0)
        self.assertEqual(self.remaining(first), 300)

        created = self._execute(rows)["operations"]
        for entry, preview_entry in zip(created, preview):
            self.assertEqual(entry["avoided_emissions"], preview_entry["avoided_emissions"])
            operation = Operation.objects.get(pk=entry["operation_id"])
            self.assertAlmostEqual(
                entry["avoided_emissions"], truncate(sum(d.avoided_emissions for d in operation.details.all()))
            )

    def test_volume_repayment_can_report_zero_emissions(self):
        """Zero avoided emissions is a numeric zero, not an absent debt-only value."""
        lot = self.create_lot(100)
        OperationDetail.objects.filter(lot=lot).update(emission_rate_per_mj=94)
        self.create_debt(lot, 50)
        rows = [self._row(lot, 10)]

        for mode in ("validate", "create"):
            with self.subTest(mode=mode):
                entry = self._execute(rows, mode=mode)["operations"][0]
                self.assertEqual(entry["avoided_emissions"], 0.0)

    def test_rejects_a_biofuel_and_category_without_open_debt(self):
        """Should report a missing debt for the biofuel and category of the rows."""
        lot = self.create_lot(1000)

        messages = self._validation_messages([self._row(lot, 100)])

        self.assertIn("Aucune dette à acquitter pour ce biocarburant et cette catégorie.", messages)
        self.assertFalse(Operation.objects.filter(type=Operation.DEBT_REPAYMENT).exists())

    def test_rejects_legacy_excel_operation_type(self):
        """The internal operation type is not accepted as an Excel value."""
        lot = self.create_lot()
        self.create_debt(lot, 100)
        with self.assertRaises(ExcelValidationError) as context:
            self._execute([self._row(lot, 10, operation_type=Operation.DEBT_REPAYMENT)])
        self.assertEqual(context.exception.validation_errors[0]["row"], 3)
        self.assertIn("operation_type", context.exception.validation_errors[0]["errors"])
        self.assertFalse(Operation.objects.filter(type=Operation.DEBT_REPAYMENT).exists())

    def test_tco2_repayment_preview_and_creation_spread_fifo(self):
        """Real tCO2 planning splits liters over the oldest debts in preview and creation."""
        lot = self.create_lot(100)
        first = self.create_debt(lot, 0.01)
        second = self.create_debt(lot, 1)
        TiruertDebt.objects.filter(pk__in=[first.pk, second.pk]).update(type=TiruertDebt.TCO2)
        rows = [self._row(lot, 10, operation_type=EXCEL_DEBT_REPAYMENT_TCO2)]

        preview = self._execute(rows, mode="validate")["operations"]
        self.assertEqual([entry["debt"]["id"] for entry in preview], [first.id, second.id])
        self.assertTrue(all(entry["debt_type"] == TiruertDebt.TCO2 for entry in preview))
        self.assertTrue(all(entry["operation_id"] is None for entry in preview))
        self.assertEqual(self.remaining(first), 0.01)
        self.assertFalse(Operation.objects.filter(type=Operation.DEBT_REPAYMENT).exists())

        created = self._execute(rows)["operations"]
        self.assertEqual([entry["total_volume"] for entry in created], [entry["total_volume"] for entry in preview])
        self.assertEqual([entry["debt"]["id"] for entry in created], [first.id, second.id])
        for entry in created:
            operation = Operation.objects.get(pk=entry["operation_id"])
            self.assertEqual(operation.type, Operation.DEBT_REPAYMENT)
            self.assertEqual(operation.status, Operation.DRAFT)
            self.assertEqual(operation.debt_id, entry["debt"]["id"])
        self.assertEqual(self.remaining(first), 0)
        self.assertGreater(self.remaining(second), 0)
        self.assertLess(self.remaining(second), 1)
        self.assertAlmostEqual(self.lot_balance(lot), 90)

    def test_tco2_preview_and_creation_accept_truncated_repayment(self):
        """A repayment of 0.019 tCO2 is displayed as 0.01 and created for a debt of 0.01."""
        self.biofuel.pci_litre = 20
        self.biofuel.renewable_energy_share = 1
        self.biofuel.save(update_fields=["pci_litre", "renewable_energy_share"])
        lot = self.create_lot(100)
        OperationDetail.objects.filter(lot=lot).update(emission_rate_per_mj=44)
        debt = self.create_debt(lot, 0.01)
        TiruertDebt.objects.filter(pk=debt.pk).update(type=TiruertDebt.TCO2)
        rows = [self._row(lot, 19, operation_type=EXCEL_DEBT_REPAYMENT_TCO2)]

        preview = self._execute(rows, mode="validate")["operations"][0]
        self.assertAlmostEqual(preview["avoided_emissions"], 0.01)
        self.assertEqual(preview["total_volume"], 19)
        self.assertAlmostEqual(self.remaining(debt), 0.01)

        created = self._execute(rows)["operations"][0]
        self.assertAlmostEqual(created["avoided_emissions"], preview["avoided_emissions"])
        self.assertEqual(created["total_volume"], 19)
        operation = Operation.objects.get(id=created["operation_id"])
        self.assertAlmostEqual(operation.details.get().avoided_emissions, 0.019)
        self.assertEqual(self.remaining(debt), 0)

    def test_tco2_preview_uses_backend_tolerance_near_a_cent(self):
        """A repayment just below 0.02 tCO2 uses the backend truncation tolerance."""
        self.biofuel.pci_litre = 20
        self.biofuel.renewable_energy_share = 1
        self.biofuel.save(update_fields=["pci_litre", "renewable_energy_share"])
        lot = self.create_lot(100)
        OperationDetail.objects.filter(lot=lot).update(emission_rate_per_mj=44.00125)
        debt = self.create_debt(lot, 0.02)
        TiruertDebt.objects.filter(pk=debt.pk).update(type=TiruertDebt.TCO2)
        rows = [self._row(lot, 20, operation_type=EXCEL_DEBT_REPAYMENT_TCO2)]

        preview = self._execute(rows, mode="validate")["operations"][0]
        self.assertEqual(preview["avoided_emissions"], 0.02)
        created = self._execute(rows)["operations"][0]
        self.assertEqual(created["avoided_emissions"], 0.02)
        self.assertEqual(self.remaining(debt), 0)

    def test_tco2_repayment_uses_ledger_biofuel_not_excel_or_lot_biofuel(self):
        """Excel repayment uses ledger PCI and renewable share, not Excel or lot biofuel values."""
        self.biofuel.pci_litre = 10
        self.biofuel.renewable_energy_share = 0.75
        self.biofuel.save(update_fields=["pci_litre", "renewable_energy_share"])
        lot_biofuel = Biocarburant.objects.get(code="EMHV")
        lot_biofuel.pci_litre = 20
        lot_biofuel.renewable_energy_share = 0.5
        lot_biofuel.save(update_fields=["pci_litre", "renewable_energy_share"])
        lot = self.create_lot(100)
        lot.biofuel = lot_biofuel
        lot.save(update_fields=["biofuel"])
        first = self.create_debt(lot, 0.01)
        second = self.create_debt(lot, 0.1)
        TiruertDebt.objects.filter(pk__in=[first.pk, second.pk]).update(type=TiruertDebt.TCO2)
        row = self._row(lot, 30, operation_type=EXCEL_DEBT_REPAYMENT_TCO2, lot_pci_litre=99999)
        rate = Decimal("81.5") * Decimal(str(self.biofuel.pci_litre)) * Decimal("0.75") / Decimal(1_000_000)
        first_volume = (Decimal("0.01") / rate).quantize(Decimal("0.01"), rounding=ROUND_CEILING)

        preview = self._execute([row], mode="validate")["operations"]
        self.assertEqual([entry["debt"]["id"] for entry in preview], [first.id, second.id])
        self.assertEqual([entry["total_volume"] for entry in preview], [float(first_volume), float(30 - first_volume)])
        self.assertAlmostEqual(preview[0]["avoided_emissions"], truncate(float(first_volume * rate)))
        self.assertGreaterEqual(preview[0]["avoided_emissions"], first.value)
        self.assertAlmostEqual(preview[1]["avoided_emissions"], truncate(float((30 - first_volume) * rate)))
        self.assertEqual(self.remaining(first), 0.01)

        created = self._execute([row])["operations"]
        self.assertEqual([entry["total_volume"] for entry in created], [entry["total_volume"] for entry in preview])
        for entry, preview_entry in zip(created, preview):
            self.assertEqual(entry["avoided_emissions"], preview_entry["avoided_emissions"])
            operation = Operation.objects.get(pk=entry["operation_id"])
            self.assertEqual(operation.renewable_energy_share, self.biofuel.renewable_energy_share)
            self.assertAlmostEqual(
                entry["avoided_emissions"], truncate(sum(d.avoided_emissions for d in operation.details.all()))
            )
        self.assertEqual(self.remaining(first), 0)
        self.assertAlmostEqual(self.remaining(second), 0.1 - truncate(float((30 - first_volume) * rate)))

    def test_both_debt_types_are_separate_and_share_stock(self):
        """Both types target their own debt and jointly consume the selected lot."""
        lot = self.create_lot(100)
        volume_debt = self.create_debt(lot, 30)
        tco2_debt = self.create_debt(lot, 1)
        TiruertDebt.objects.filter(pk=tco2_debt.pk).update(type=TiruertDebt.TCO2)
        rows = [
            self._row(lot, 30),
            self._row(lot, 40, operation_type=EXCEL_DEBT_REPAYMENT_TCO2),
        ]
        preview = self._execute(rows, mode="validate")["operations"]
        self.assertEqual([entry["debt_type"] for entry in preview], [TiruertDebt.VOLUME, TiruertDebt.TCO2])
        self.assertEqual([entry["debt"]["id"] for entry in preview], [volume_debt.id, tco2_debt.id])
        created = self._execute(rows)["operations"]
        self.assertEqual([entry["debt_type"] for entry in created], [TiruertDebt.VOLUME, TiruertDebt.TCO2])
        self.assertAlmostEqual(self.lot_balance(lot), 30)
        self.assertEqual(self.remaining(volume_debt), 0)
        self.assertLess(self.remaining(tco2_debt), 1)

    def test_both_debt_types_cannot_overspend_shared_stock(self):
        """Groups that pass individual stock checks still fail when their combined volume is excessive."""
        lot = self.create_lot(100)
        volume_debt = self.create_debt(lot, 100)
        tco2_debt = self.create_debt(lot, 1)
        TiruertDebt.objects.filter(pk=tco2_debt.pk).update(type=TiruertDebt.TCO2)
        messages = self._validation_messages(
            [self._row(lot, 60), self._row(lot, 60, operation_type=EXCEL_DEBT_REPAYMENT_TCO2)]
        )
        self.assertTrue(any("Volume insuffisant" in message for message in messages))
        self.assertFalse(Operation.objects.filter(type=Operation.DEBT_REPAYMENT).exists())
        self.assertEqual(self.remaining(volume_debt), 100)
        self.assertEqual(self.remaining(tco2_debt), 1)

    def test_tco2_duplicate_lot_rows_keep_centiliter_precision(self):
        """Valid decimal inputs are aggregated without introducing binary float residue."""
        lot = self.create_lot(100)
        debt = self.create_debt(lot, 1)
        TiruertDebt.objects.filter(pk=debt.pk).update(type=TiruertDebt.TCO2)
        rows = [self._row(lot, volume, operation_type=EXCEL_DEBT_REPAYMENT_TCO2) for volume in (0.1, 0.2)]
        entry = self._execute(rows)["operations"][0]
        self.assertEqual(entry["total_volume"], 0.3)
        self.assertEqual(Operation.objects.get(pk=entry["operation_id"]).details.get().volume, 0.3)

    def test_excel_rejects_subcentiliter_volumes_before_creation(self):
        lot = self.create_lot(1000)
        rows = [
            self._row(lot, 100.119, operation_type=operation_type, **extra)
            for operation_type, extra in (
                (Operation.TRANSFERT, {"credited_entity": self.other_entity.id}),
                (Operation.TENEUR, {}),
                (EXCEL_DEBT_REPAYMENT_VOLUME, {}),
                (EXCEL_DEBT_REPAYMENT_TCO2, {}),
            )
        ]
        file = BytesIO()
        with xlsxwriter.Workbook(file, {"in_memory": True}) as workbook:
            sheet = workbook.add_worksheet()
            keys = list(rows[0])
            for col, key in enumerate(keys):
                sheet.write(0, col, key)
                sheet.write(1, col, key)
                for row_index, row in enumerate(rows, start=2):
                    if row.get(key) is not None:
                        sheet.write(row_index, col, row[key])

        for mode in ("validate", "create"):
            with self.subTest(mode=mode):
                file.seek(0)
                with self.assertRaises(ExcelValidationError) as context:
                    OperationExcelImportService.execute(file, mode, self.entity)
                errors = context.exception.validation_errors
                self.assertEqual([error["row"] for error in errors], [3, 4, 5, 6])
                self.assertTrue(all("volume" in error["errors"] for error in errors))
                self.assertFalse(
                    Operation.objects.filter(
                        type__in=[Operation.TRANSFERT, Operation.TENEUR, Operation.DEBT_REPAYMENT]
                    ).exists()
                )

    def test_tco2_debt_blocks_other_debits(self):
        """An open tCO2 debt still blocks other operations in the same import."""
        lot = self.create_lot(100)
        debt = self.create_debt(lot, 1)
        TiruertDebt.objects.filter(pk=debt.pk).update(type=TiruertDebt.TCO2)
        messages = self._validation_messages(
            [
                self._row(lot, 10, operation_type=EXCEL_DEBT_REPAYMENT_TCO2),
                self._row(lot, 10, operation_type=Operation.TENEUR),
            ]
        )
        self.assertTrue(any("Une dette est ouverte" in message for message in messages))
        self.assertFalse(Operation.objects.filter(type=Operation.DEBT_REPAYMENT).exists())

    def test_tco2_errors_do_not_create_other_groups(self):
        """Missing tCO2 debt, excess, invalid centiliters and recipients reject the entire import."""
        lot = self.create_lot(1000)
        volume_debt = self.create_debt(lot, 100)
        tco2_row = self._row(lot, 10, operation_type=EXCEL_DEBT_REPAYMENT_TCO2)
        messages = self._validation_messages([self._row(lot, 10), tco2_row])
        self.assertTrue(any("Aucune dette" in message for message in messages))
        tco2_debt = self.create_debt(lot, 0.01)
        TiruertDebt.objects.filter(pk=tco2_debt.pk).update(type=TiruertDebt.TCO2)
        messages = self._validation_messages([self._row(lot, 10), tco2_row])
        self.assertTrue(any("dépasse la dette restante" in message for message in messages), messages)
        self.assertFalse(Operation.objects.filter(type=Operation.DEBT_REPAYMENT).exists())
        self.assertEqual(self.remaining(volume_debt), 100)
        with self.assertRaises(ExcelValidationError) as context:
            self._execute([self._row(lot, 10), {**tco2_row, "volume": 0.005}])
        self.assertEqual(context.exception.validation_errors[0]["row"], 4)
        self.assertIn("volume", context.exception.validation_errors[0]["errors"])
        self.assertFalse(Operation.objects.filter(type=Operation.DEBT_REPAYMENT).exists())
        with self.assertRaises(ExcelValidationError) as context:
            self._execute([{**tco2_row, "credited_entity": self.other_entity.id}])
        self.assertIn("credited_entity", context.exception.validation_errors[0]["errors"])

    def test_generated_workbook_can_repay_tco2_debt(self):
        """A downloaded workbook with a calculated cell can be validated and imported."""
        lot = self.create_lot(100)
        debt = self.create_debt(lot, 1)
        TiruertDebt.objects.filter(pk=debt.pk).update(type=TiruertDebt.TCO2)
        template = create_operation_import_template(self.entity.id)
        self.addCleanup(os.remove, template.name)
        self.addCleanup(template.close)
        workbook = load_workbook(template)
        self.addCleanup(workbook.close)
        sheet = workbook.worksheets[0]
        row = next(row for row in range(3, sheet.max_row + 1) if sheet.cell(row, 2).value == lot.id)
        sheet.cell(row, 8).value = 10
        sheet.cell(row, 9).value = EXCEL_DEBT_REPAYMENT_TCO2
        self.assertEqual(sheet.cell(row, 12).data_type, "f")
        file = BytesIO()
        workbook.save(file)

        file.seek(0)
        preview = OperationExcelImportService.execute(file, "validate", self.entity)["operations"][0]
        self.assertEqual(preview["debt"]["id"], debt.id)
        self.assertEqual(preview["debt_type"], TiruertDebt.TCO2)
        self.assertEqual(self.remaining(debt), 1)

        file.seek(0)
        created = OperationExcelImportService.execute(file, "create", self.entity)["operations"][0]
        self.assertEqual(Operation.objects.get(pk=created["operation_id"]).debt_id, debt.id)
        self.assertLess(self.remaining(debt), 1)

    def test_rejects_a_volume_above_the_remaining_debt(self):
        """Should compare the total of the rows with the remaining volume of all the open debts."""
        lot = self.create_lot(1000)
        self.create_debt(lot, 100)
        self.create_debt(lot, 50)

        messages = self._validation_messages([self._row(lot, 100), self._row(lot, 60)])

        self.assertEqual(messages, ["Le volume à acquitter (160.0 L) dépasse la dette restante (150.0 L)."])

    def test_rejects_a_volume_above_the_lot_balance(self):
        """Should still check that the lots hold the requested volume."""
        small_lot = self.create_lot(100)
        self.create_debt(small_lot, 500)

        messages = self._validation_messages([self._row(small_lot, 200)])

        self.assertEqual(len(messages), 1)
        self.assertIn("Volume insuffisant", messages[0])

    def test_rejects_a_recipient(self):
        """Should reject a credited entity on a repayment row, with its Excel row number."""
        lot = self.create_lot(1000)
        self.create_debt(lot, 300)

        with self.assertRaises(ExcelValidationError) as context:
            self._execute([self._row(lot, 100, credited_entity=self.other_entity.id)])

        (error,) = context.exception.validation_errors
        self.assertEqual(error["row"], 3)
        self.assertIn("credited_entity", error["errors"])

    def test_rejects_a_debit_operation_while_the_debt_is_open(self):
        """Should refuse a TENEUR of the same biofuel and category in the same file as the repayment."""
        lot = self.create_lot(1000)
        self.create_debt(lot, 300)

        messages = self._validation_messages([self._row(lot, 100), self._row(lot, 50, operation_type=Operation.TENEUR)])

        self.assertTrue(any("Une dette est ouverte" in message for message in messages))
        self.assertFalse(Operation.objects.filter(type=Operation.DEBT_REPAYMENT).exists())


class OperationExcelImportServiceLedgerBiofuelTest(TestCase):
    """Import of a lot whose ledger biofuel differs from the one stored on the lot (e.g. EMHV lot booked as EMAG)."""

    fixtures = [
        "json/biofuels.json",
        "json/feedstock.json",
        "json/countries.json",
        "json/entities.json",
        "json/depots.json",
    ]

    @classmethod
    def setUpTestData(cls):
        # Reuse fixture entities: CarbureLotFactory caches entities in factory.Iterator, so created ones would leak.
        operators = Entity.objects.filter(entity_type=Entity.OPERATOR).order_by("id")
        cls.entity, cls.recipient = operators[:2]
        for entity in (cls.entity, cls.recipient):
            entity.is_enabled = True
            entity.is_tiruert_liable = True
            entity.accise_number = f"ACC-{entity.id}"
            entity.save()
        cls.lot_biofuel = Biocarburant.objects.get(code="EMHV")
        cls.ledger_biofuel = Biocarburant.objects.get(code="EMAG")
        cls.lot = CarbureLotFactory.create(
            carbure_client=cls.entity,
            feedstock=MatierePremiere.biofuel.filter(category="ANN-IX-B").first(),
            biofuel=cls.lot_biofuel,
            lot_status="FROZEN",
            volume=1000,
        )
        # Operations created from lots convert EMHV/EMHU/EMHA/B100 to EMAG, so the credit is booked under EMAG.
        credit = Operation.objects.create(
            type=Operation.MAC_BIO,
            status=Operation.VALIDATED,
            customs_category="ANN-IX-B",
            biofuel=cls.ledger_biofuel,
            credited_entity=cls.entity,
        )
        OperationDetail.objects.create(operation=credit, lot=cls.lot, volume=1000, emission_rate_per_mj=10)

    def _execute(self, row_extra):
        rows = [
            {
                "lot_id": self.lot.id,
                "volume": 100,
                "operation_type": "TRANSFERT",
                "credited_entity": self.recipient.id,
                **row_extra,
            }
        ]
        with (
            patch("tiruert.services.operation_excel_import.ExcelImporter.parse", return_value=rows),
            patch.object(DeclarationPeriodService, "get_current_declaration_year", return_value=2026),
        ):
            return OperationExcelImportService.execute(Mock(), "validate", self.entity)

    def test_execute_validates_lot_booked_under_another_biofuel_than_its_own(self):
        """Should use the biofuel and category of the template row, where the lot volume is actually available."""
        result = self._execute({"biofuel": "EMAG", "customs_category": "ANN-IX-B"})

        (group,) = result["operations"]
        self.assertEqual(group["biofuel"], "EMAG")
        self.assertEqual(group["customs_category"], "ANN-IX-B")
        self.assertEqual(group["total_volume"], 100)
        self.assertIsNone(group["debt_type"])

    def test_execute_reports_rows_without_biofuel_and_customs_category(self):
        """Should reject rows missing the biofuel and customs category columns, with their Excel row number."""
        with self.assertRaises(ExcelValidationError) as context:
            self._execute({})

        (error,) = context.exception.validation_errors
        self.assertEqual(error["row"], 3)
        self.assertEqual(set(error["errors"]), {"biofuel", "customs_category"})

    def test_execute_reports_lot_without_volume_for_the_wrong_biofuel(self):
        """Should still report an unavailable volume when the row targets a biofuel the lot is not booked under."""
        with self.assertRaises(ExcelValidationError) as context:
            self._execute({"biofuel": "ETH", "customs_category": "ANN-IX-B"})

        self.assertEqual(
            context.exception.validation_errors,
            [{"errors": {"validation": [f"{self.lot.id}: Ce lot n'a pas de volume disponible"]}}],
        )

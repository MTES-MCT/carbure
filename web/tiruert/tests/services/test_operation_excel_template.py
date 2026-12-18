import os
from io import BytesIO
from unittest.mock import Mock, patch

import openpyxl
import xlsxwriter
from django.test import TestCase

from core.models import Biocarburant, Entity
from entity.factories import EntityFactory
from tiruert.models import Operation, OperationDetail
from tiruert.services.operation_excel_template import (
    BIOFUELS_SHEET_NAME,
    DEBTS_SHEET_NAME,
    ENTITIES_SHEET_NAME,
    EXCEL_DEBT_REPAYMENT_TCO2,
    EXCEL_DEBT_REPAYMENT_VOLUME,
    FIRST_DATA_ROW,
    KEY_ROW,
    MAIN_SHEET_NAME,
    TABLE_HEADERS,
    _add_validations,
    _get_operator_lots,
    create_operation_import_template,
    get_tiruert_operator_queryset,
)


class OperationExcelTemplateServiceTest(TestCase):
    def test_backend_truncates_avoided_emissions_after_calculation(self):
        operation = Operation(biofuel=Biocarburant(pci_litre=25), renewable_energy_share=0.5)
        for emission_rate, expected in ((1.23, 1.15), (95.23, -0.01)):
            with self.subTest(emission_rate=emission_rate):
                detail = OperationDetail(operation=operation, volume=1000, emission_rate_per_mj=emission_rate)
                operation._avoided_emissions = detail.avoided_emissions
                self.assertEqual(operation.avoided_emissions, expected)

    def test_volume_validation_requires_positive_centiliter_precision(self):
        file = BytesIO()
        with xlsxwriter.Workbook(file, {"in_memory": True}) as workbook:
            _add_validations(workbook.add_worksheet(), [])
        file.seek(0)
        main_sheet = openpyxl.load_workbook(file).active
        volume_validations = [v for v in main_sheet.data_validations.dataValidation if "H3" in v.sqref]
        self.assertEqual(len(volume_validations), 1)
        volume_validation = volume_validations[0]
        self.assertEqual(volume_validation.type, "custom")
        self.assertEqual(volume_validation.formula1, "AND(ISNUMBER(H3),H3>0,ROUND(H3,2)=H3)")
        self.assertIn("H10002", volume_validation.sqref)
        self.assertTrue(volume_validation.allow_blank)
        self.assertTrue(volume_validation.showErrorMessage)
        self.assertIn(volume_validation.errorStyle, (None, "stop"))

    @classmethod
    def setUpTestData(cls):
        cls.allowed_entity_1 = EntityFactory.create(
            name="Allowed 1",
            entity_type=Entity.OPERATOR,
            is_enabled=True,
            is_tiruert_liable=True,
            accise_number="ACC-001",
        )
        cls.allowed_entity_2 = EntityFactory.create(
            name="Allowed 2",
            entity_type=Entity.OPERATOR,
            is_enabled=True,
            is_tiruert_liable=True,
            accise_number="ACC-002",
        )
        cls.disabled_entity = EntityFactory.create(
            name="Disabled",
            entity_type=Entity.OPERATOR,
            is_enabled=False,
            is_tiruert_liable=True,
            accise_number="ACC-003",
        )
        cls.no_accise_entity = EntityFactory.create(
            name="No Accise",
            entity_type=Entity.OPERATOR,
            is_enabled=True,
            is_tiruert_liable=True,
            accise_number="",
        )
        cls.not_liable_entity = EntityFactory.create(
            name="Not Liable",
            entity_type=Entity.OPERATOR,
            is_enabled=True,
            is_tiruert_liable=False,
            accise_number="ACC-004",
        )

    def test_get_tiruert_operator_queryset_filters_and_orders_entities(self):
        """Should return only enabled, liable operator entities with an accise number, ordered by name."""
        names = list(get_tiruert_operator_queryset().values_list("name", flat=True))

        self.assertEqual(names, ["Allowed 1", "Allowed 2"])

    @patch("tiruert.services.operation_excel_template.CarbureLot.objects.filter")
    @patch("tiruert.services.operation_excel_template.BalanceService.calculate_balance")
    @patch("tiruert.services.operation_excel_template.Operation.objects.filter")
    def test_get_operator_lots_returns_positive_balances_sorted_by_carbure_id(
        self, mock_operation_filter, mock_calculate_balance, mock_lot_filter
    ):
        """Should keep only positive balances, enrich metadata, and sort lots by carbure_id."""
        entity_id = 42
        mock_operation_filter.return_value = Mock(name="operations_queryset")
        mock_calculate_balance.return_value = {
            ("ESSENCE", "CONV", "ETH", 1): {"available_balance": 12.345, "emission_rate_per_mj": 7.89},
            ("ESSENCE", "CONV", "EMAG", 2): {"available_balance": 0, "emission_rate_per_mj": 3.21},
            ("GAZOLE", "ANN-IX-A", "HVO", 3): {"available_balance": 3.0, "emission_rate_per_mj": 1.23},
        }
        mock_lot_filter.return_value.values_list.return_value = [
            (1, "CARB-2", "Maize", 25.0),
            (3, "CARB-1", "Wheat", 30.0),
        ]

        lots = _get_operator_lots(entity_id)

        self.assertEqual([lot["carbure_id"] for lot in lots], ["CARB-1", "CARB-2"])
        self.assertEqual(lots[0]["lot_id"], 3)
        self.assertEqual(lots[0]["available_volume"], 3.0)
        self.assertEqual(lots[0]["feedstock"], "Wheat")
        self.assertEqual(lots[0]["lot_pci_litre"], 30.0)
        self.assertEqual(lots[1]["lot_id"], 1)
        self.assertEqual(lots[1]["available_volume"], 12.35)
        mock_operation_filter.assert_called_once()
        mock_calculate_balance.assert_called_once()
        mock_lot_filter.assert_called_once_with(id__in=[1, 2, 3])

    @patch("tiruert.services.operation_excel_template.DebtService.summarize_open_debts")
    @patch("tiruert.services.operation_excel_template._get_operator_lots")
    @patch("tiruert.services.operation_excel_template.get_tiruert_operator_queryset")
    def test_create_operation_import_template_builds_expected_workbook(
        self, mock_get_entities, mock_get_lots, mock_summarize_open_debts
    ):
        """Should generate a workbook with the main, entities, biofuels and debts sheets wired as expected."""
        mock_summarize_open_debts.return_value = [
            {"biofuel": Mock(code="ETH"), "customs_category": "CONV", "remaining_volume": 150.5, "remaining_tco2": 1.25},
            {"biofuel": Mock(code="HVO"), "customs_category": "CONV", "remaining_volume": 0, "remaining_tco2": 0.00614},
        ]
        mock_get_entities.return_value = [self.allowed_entity_1, self.allowed_entity_2]
        mock_get_lots.return_value = [
            {
                "lot_id": 3,
                "carbure_id": "CARB-1",
                "available_volume": 3.0,
                "emission_rate_per_mj": 1.23,
                "biofuel": "HVO",
                "customs_category": "ANN-IX-A",
                "feedstock": "Wheat",
                "lot_pci_litre": 30.0,
            },
            {
                "lot_id": 1,
                "carbure_id": "CARB-2",
                "available_volume": 12.35,
                "emission_rate_per_mj": 7.89,
                "biofuel": "ETH",
                "customs_category": "CONV",
                "feedstock": "Maize",
                "lot_pci_litre": 25.0,
            },
        ]

        Biocarburant.objects.create(
            name="Biofuel test",
            name_en="Biofuel test EN",
            description="Test biofuel",
            code="TESTBIO",
            pci_litre=12.5,
            renewable_energy_share=0.5,
        )

        fh = create_operation_import_template(self.allowed_entity_1.id)
        fh2 = create_operation_import_template(self.allowed_entity_1.id)
        self.assertNotEqual(fh.name, fh2.name)
        self.addCleanup(lambda: fh.close())
        self.addCleanup(lambda: os.path.exists(fh.name) and os.remove(fh.name))
        self.addCleanup(lambda: fh2.close())
        self.addCleanup(lambda: os.path.exists(fh2.name) and os.remove(fh2.name))

        workbook = openpyxl.load_workbook(fh.name)
        self.assertTrue(workbook.calculation.fullCalcOnLoad)
        main_sheet = workbook[MAIN_SHEET_NAME]
        entities_sheet = workbook[ENTITIES_SHEET_NAME]
        biofuels_sheet = workbook[BIOFUELS_SHEET_NAME]

        self.assertEqual(workbook.sheetnames, [MAIN_SHEET_NAME, ENTITIES_SHEET_NAME, BIOFUELS_SHEET_NAME, DEBTS_SHEET_NAME])
        debts_sheet = workbook[DEBTS_SHEET_NAME]
        self.assertEqual([cell.value for cell in debts_sheet[2]], ["ETH", "CONV", 150.5, 1.25])
        self.assertEqual(debts_sheet["D3"].value, 0.00614)
        self.assertEqual(debts_sheet.column_dimensions["D"].number_format, "0.00")
        mock_summarize_open_debts.assert_called_with(self.allowed_entity_1.id)
        operation_types = [
            validation.formula1
            for validation in main_sheet.data_validations.dataValidation
            if validation.type == "list" and EXCEL_DEBT_REPAYMENT_VOLUME in (validation.formula1 or "")
        ]
        self.assertEqual(len(operation_types), 1)
        self.assertIn(EXCEL_DEBT_REPAYMENT_TCO2, operation_types[0])
        self.assertNotIn("DEBT_REPAYMENT", operation_types[0])
        self.assertEqual(main_sheet[1][0].value, TABLE_HEADERS[0][0])
        self.assertEqual(main_sheet[1][len(TABLE_HEADERS) - 1].value, TABLE_HEADERS[-1][0])
        self.assertEqual(main_sheet[2][0].value, TABLE_HEADERS[0][1])
        self.assertEqual(main_sheet[3][0].value, "CARB-1")
        self.assertEqual(main_sheet[3][1].value, 3)
        self.assertEqual(main_sheet[3][7].value, None)
        self.assertEqual(main_sheet[4][0].value, "CARB-2")
        self.assertEqual(main_sheet[4][1].value, 1)
        self.assertEqual(entities_sheet[2][0].value, self.allowed_entity_1.name)
        self.assertEqual(entities_sheet[3][0].value, self.allowed_entity_2.name)
        self.assertEqual(entities_sheet[2][1].value, self.allowed_entity_1.id)
        self.assertEqual(entities_sheet[3][1].value, self.allowed_entity_2.id)
        self.assertEqual(main_sheet.sheet_state, "visible")
        self.assertEqual(entities_sheet.sheet_state, "visible")
        self.assertEqual(biofuels_sheet[1][0].value, "Biocarburant")
        self.assertEqual(biofuels_sheet[1][1].value, "PCI/L")
        self.assertEqual(biofuels_sheet[2][0].value, "TESTBIO")
        self.assertEqual(biofuels_sheet[2][1].value, 12.5)
        self.assertEqual(biofuels_sheet[2][2].value, 0.5)
        emissions = main_sheet["L3"]
        self.assertEqual(
            emissions.value,
            '=IF(H3="","",IFERROR(IF(OR(ISBLANK(M3),'
            'ISBLANK(INDEX(Biocarburants!$C:$C,MATCH(D3,Biocarburants!$A:$A,0)))),"Indisponible",'
            "ROUND(H3*M3*INDEX(Biocarburants!$C:$C,MATCH(D3,Biocarburants!$A:$A,0))*(94-C3)/1000000,3)),"
            '"Indisponible"))',
        )
        self.assertEqual(main_sheet["M3"].value, 30)
        self.assertTrue(main_sheet["M3"].protection.locked)
        self.assertTrue(main_sheet.column_dimensions["M"].hidden)
        self.assertTrue(emissions.protection.locked)
        self.assertFalse(main_sheet["H3"].protection.locked)
        self.assertTrue(main_sheet.protection.sheet)
        self.assertEqual(emissions.number_format, "0.000")
        self.assertGreaterEqual(len(main_sheet.data_validations.dataValidation), 4)
        self.assertEqual(main_sheet.row_dimensions[KEY_ROW + 1].hidden, True)
        self.assertEqual(main_sheet.column_dimensions["B"].hidden, True)
        self.assertEqual(main_sheet.column_dimensions["K"].hidden, True)
        self.assertEqual(main_sheet.column_dimensions["B"].hidden, True)
        self.assertEqual(main_sheet.cell(row=FIRST_DATA_ROW + 1, column=10).value, None)

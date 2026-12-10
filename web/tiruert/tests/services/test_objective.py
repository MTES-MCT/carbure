from datetime import date
from unittest.mock import Mock, patch

from django.test import TestCase
from rest_framework.exceptions import ValidationError

from tiruert.models import Objective
from tiruert.models.elec_operation import ElecOperation
from tiruert.services.objective import ObjectiveService
from tiruert.services.teneur import GHG_REFERENCE_RED_II


class ObjectiveServiceApplyGhgConversionTest(TestCase):
    """Unit tests for ObjectiveService.apply_ghg_conversion() method."""

    def test_apply_ghg_conversion_converts_mj_to_tco2(self):
        """Test apply_ghg_conversion converts MJ to tCO2 using GHG_REFERENCE_RED_II."""
        value_mj = 5000  # MJ
        expected = value_mj * GHG_REFERENCE_RED_II / 1_000_000

        result = ObjectiveService.apply_ghg_conversion(value_mj)
        self.assertEqual(result, expected)

    def test_apply_ghg_conversion_returns_zero_for_zero_input(self):
        """Test apply_ghg_conversion returns 0 for 0 input."""
        result = ObjectiveService.apply_ghg_conversion(0)
        self.assertEqual(result, 0)


class ObjectiveServiceApplyElecGhgConversionTest(TestCase):
    """Unit tests for ObjectiveService.apply_elec_ghg_conversion() method."""

    def test_apply_elec_ghg_conversion_converts_mj_to_tco2(self):
        """Test apply_elec_ghg_conversion converts MJ to tCO2 using ElecOperation.EMISSION_RATE_PER_MJ."""
        value_mj = 5000  # MJ
        expected = value_mj * ElecOperation.EMISSION_RATE_PER_MJ / 1_000_000

        result = ObjectiveService.apply_elec_ghg_conversion(value_mj)
        self.assertEqual(result, expected)

    def test_apply_elec_ghg_conversion_returns_zero_for_zero_input(self):
        """Test apply_elec_ghg_conversion returns 0 for 0 input."""
        result = ObjectiveService.apply_elec_ghg_conversion(0)
        self.assertEqual(result, 0)


class ObjectiveServiceCalculatePenaltyTest(TestCase):
    """Unit tests for ObjectiveService._calcule_penalty() method."""

    def test_calcule_penalty_returns_penalty_when_teneur_below_target(self):
        """Test _calcule_penalty calculates penalty when teneur is below target."""
        penalty_rate = 100  # c€/GJ
        teneur = 500_000  # MJ
        target = 1_000_000  # MJ

        result = ObjectiveService._calcule_penalty(penalty_rate, teneur, target, tCO2=False)

        # diff = (1_000_000 - 500_000) / 1000 = 500 GJ
        # penalty = 500 * 100 = 50_000
        self.assertEqual(result, 50_000)

    def test_calcule_penalty_returns_zero_when_teneur_equals_target(self):
        """Test _calcule_penalty returns 0 when teneur equals target."""
        penalty_rate = 100
        teneur = 1_000_000
        target = 1_000_000

        result = ObjectiveService._calcule_penalty(penalty_rate, teneur, target)
        self.assertEqual(result, 0)

    def test_calcule_penalty_returns_zero_when_teneur_exceeds_target(self):
        """Test _calcule_penalty returns 0 when teneur exceeds target."""
        penalty_rate = 100
        teneur = 1_500_000
        target = 1_000_000

        result = ObjectiveService._calcule_penalty(penalty_rate, teneur, target)
        self.assertEqual(result, 0)

    def test_calcule_penalty_returns_zero_when_penalty_is_none(self):
        """Test _calcule_penalty returns 0 when penalty rate is None."""
        result = ObjectiveService._calcule_penalty(None, 500_000, 1_000_000)
        self.assertEqual(result, 0)

    def test_calcule_penalty_returns_zero_when_target_is_none(self):
        """Test _calcule_penalty returns 0 when target is None."""
        result = ObjectiveService._calcule_penalty(100, 500_000, None)
        self.assertEqual(result, 0)

    def test_calcule_penalty_returns_zero_when_target_is_zero(self):
        """Test _calcule_penalty returns 0 when target is 0."""
        result = ObjectiveService._calcule_penalty(100, 500_000, 0)
        self.assertEqual(result, 0)

    def test_calcule_penalty_in_tco2_mode_does_not_divide_by_1000(self):
        """Test _calcule_penalty in tCO2 mode doesn't divide diff by 1000."""
        penalty_rate = 100  # c€/tCO2
        teneur = 50  # tCO2
        target = 100  # tCO2

        result = ObjectiveService._calcule_penalty(penalty_rate, teneur, target, tCO2=True)

        # diff = 100 - 50 = 50 tCO2 (no division by 1000)
        # penalty = 50 * 100 = 5_000
        self.assertEqual(result, 5_000)


class ObjectiveServiceCalculateTargetForObjectiveTest(TestCase):
    """Unit tests for ObjectiveService._calculate_target_for_objective() method."""

    def test_calculate_target_multiplies_target_by_energy_basis(self):
        """Test _calculate_target_for_objective multiplies target by energy_basis."""
        target = 0.1  # 10%
        energy_basis = 10_000_000  # MJ

        result = ObjectiveService._calculate_target_for_objective(target, energy_basis)
        self.assertEqual(result, 1_000_000)  # 10% of 10M = 1M

    def test_calculate_target_with_zero_target(self):
        """Test _calculate_target_for_objective returns 0 when target is 0."""
        result = ObjectiveService._calculate_target_for_objective(0, 10_000_000)
        self.assertEqual(result, 0)

    def test_calculate_target_with_zero_energy_basis(self):
        """Test _calculate_target_for_objective returns 0 when energy_basis is 0."""
        result = ObjectiveService._calculate_target_for_objective(0.1, 0)
        self.assertEqual(result, 0)


class ObjectiveServiceGetGlobalObjectiveAndPenaltyTest(TestCase):
    """Unit tests for ObjectiveService.get_global_objective_and_penalty() method."""

    def test_get_global_objective_returns_target_penalty_percent(self):
        """Test get_global_objective_and_penalty returns target, penalty, and target_percent."""
        mock_queryset = Mock()
        mock_queryset.filter.return_value.values.return_value.first.return_value = {
            "target": 0.1,
            "penalty": 100,
        }
        energy_basis = 10_000_000

        target, penalty, target_percent = ObjectiveService.get_global_objective_and_penalty(mock_queryset, energy_basis)

        self.assertEqual(target, 1_000_000)  # 10% of 10M
        self.assertEqual(penalty, 100)
        self.assertEqual(target_percent, 0.1)

    def test_get_global_objective_returns_zeros_when_no_objective(self):
        """Test get_global_objective_and_penalty returns zeros when no objective found."""
        mock_queryset = Mock()
        mock_queryset.filter.return_value.values.return_value.first.return_value = None

        target, penalty, target_percent = ObjectiveService.get_global_objective_and_penalty(mock_queryset, 10_000_000)

        self.assertEqual(target, 0)
        self.assertEqual(penalty, 0)
        self.assertEqual(target_percent, 0)


class ObjectiveServiceAggregateObjectivesTest(TestCase):
    """Unit tests for ObjectiveService.aggregate_objectives() method."""

    def test_aggregate_objectives_returns_none_for_empty_list(self):
        """Test aggregate_objectives returns None for empty list."""
        result = ObjectiveService.aggregate_objectives([])

        self.assertIsNone(result)

    def test_aggregate_objectives_returns_single_item_unchanged(self):
        """Test aggregate_objectives returns single item structure unchanged."""
        objectives = [
            {
                "main": {
                    "available_balance": 100,
                    "target": 200,
                    "pending_teneur": 50,
                    "declared_teneur": 30,
                    "penalty": 10,
                    "energy_basis": 1000,
                    "target_percent": 0.1,
                },
                "sectors": [
                    {
                        "code": "ESSENCE",
                        "available_balance": 100,
                        "pending_teneur": 50,
                        "declared_teneur": 30,
                        "objective": {"target_mj": 200, "penalty": 10},
                    }
                ],
                "categories": [
                    {
                        "code": "CONV",
                        "available_balance": 80,
                        "pending_teneur": 40,
                        "declared_teneur": 20,
                        "objective": {"target_mj": 150, "penalty": 5},
                    }
                ],
            }
        ]

        result = ObjectiveService.aggregate_objectives(objectives)

        self.assertEqual(result["main"]["available_balance"], 100)
        self.assertEqual(result["main"]["target_percent"], 0.1)
        self.assertEqual(len(result["sectors"]), 1)
        self.assertEqual(len(result["categories"]), 1)

    def test_aggregate_objectives_sums_main_values(self):
        """Test aggregate_objectives sums main values across multiple objectives."""
        objectives = [
            {
                "main": {
                    "available_balance": 100,
                    "target": 200,
                    "pending_teneur": 50,
                    "declared_teneur": 30,
                    "penalty": 10,
                    "energy_basis": 1000,
                    "target_percent": 0.1,
                },
                "sectors": [],
                "categories": [],
            },
            {
                "main": {
                    "available_balance": 150,
                    "target": 300,
                    "pending_teneur": 60,
                    "declared_teneur": 40,
                    "penalty": 15,
                    "energy_basis": 1500,
                    "target_percent": 0.1,
                },
                "sectors": [],
                "categories": [],
            },
        ]

        result = ObjectiveService.aggregate_objectives(objectives)

        self.assertEqual(result["main"]["available_balance"], 250)  # 100 + 150
        self.assertEqual(result["main"]["target"], 500)  # 200 + 300
        self.assertEqual(result["main"]["pending_teneur"], 110)  # 50 + 60
        self.assertEqual(result["main"]["declared_teneur"], 70)  # 30 + 40
        self.assertEqual(result["main"]["penalty"], 25)  # 10 + 15
        self.assertEqual(result["main"]["energy_basis"], 2500)  # 1000 + 1500

    def test_aggregate_objectives_takes_first_non_none_target_percent(self):
        """Test aggregate_objectives takes first non-None target_percent."""
        main_base = {
            "available_balance": 0,
            "target": 0,
            "pending_teneur": 0,
            "declared_teneur": 0,
            "penalty": 0,
            "energy_basis": 0,
        }
        objectives = [
            {"main": {**main_base, "target_percent": None}, "sectors": [], "categories": []},
            {"main": {**main_base, "target_percent": 0.15}, "sectors": [], "categories": []},
            {"main": {**main_base, "target_percent": 0.20}, "sectors": [], "categories": []},
        ]

        result = ObjectiveService.aggregate_objectives(objectives)

        self.assertEqual(result["main"]["target_percent"], 0.15)  # First non-None

    def test_aggregate_objectives_aggregates_sectors_by_code(self):
        """Test aggregate_objectives aggregates sectors with same code."""
        main_base = {
            "available_balance": 0,
            "target": 0,
            "pending_teneur": 0,
            "declared_teneur": 0,
            "penalty": 0,
            "energy_basis": 0,
            "target_percent": 0.1,
        }
        objectives = [
            {
                "main": main_base,
                "sectors": [
                    {
                        "code": "ESSENCE",
                        "available_balance": 100,
                        "pending_teneur": 50,
                        "declared_teneur": 30,
                        "objective": {"target_mj": 200, "penalty": 10},
                    },
                    {
                        "code": "GAZOLE",
                        "available_balance": 80,
                        "pending_teneur": 40,
                        "declared_teneur": 20,
                        "objective": {"target_mj": 150, "penalty": 5},
                    },
                ],
                "categories": [],
            },
            {
                "main": main_base,
                "sectors": [
                    {
                        "code": "ESSENCE",
                        "available_balance": 120,
                        "pending_teneur": 60,
                        "declared_teneur": 40,
                        "objective": {"target_mj": 250, "penalty": 12},
                    },
                ],
                "categories": [],
            },
        ]

        result = ObjectiveService.aggregate_objectives(objectives)

        self.assertEqual(len(result["sectors"]), 2)  # ESSENCE and GAZOLE

        # Find ESSENCE sector
        essence_sector = next((s for s in result["sectors"] if s["code"] == "ESSENCE"), None)
        self.assertIsNotNone(essence_sector)
        self.assertEqual(essence_sector["available_balance"], 220)  # 100 + 120
        self.assertEqual(essence_sector["pending_teneur"], 110)  # 50 + 60
        self.assertEqual(essence_sector["declared_teneur"], 70)  # 30 + 40
        self.assertEqual(essence_sector["objective"]["target_mj"], 450)  # 200 + 250
        self.assertEqual(essence_sector["objective"]["penalty"], 22)  # 10 + 12

        # GAZOLE should be unchanged (only one entry)
        gazole_sector = next((s for s in result["sectors"] if s["code"] == "GAZOLE"), None)
        self.assertIsNotNone(gazole_sector)
        self.assertEqual(gazole_sector["available_balance"], 80)

    def test_aggregate_objectives_aggregates_categories_by_code(self):
        """Test aggregate_objectives aggregates categories with same code."""
        main_base = {
            "available_balance": 0,
            "target": 0,
            "pending_teneur": 0,
            "declared_teneur": 0,
            "penalty": 0,
            "energy_basis": 0,
            "target_percent": 0.1,
        }
        objectives = [
            {
                "main": main_base,
                "sectors": [],
                "categories": [
                    {
                        "code": "CONV",
                        "available_balance": 100,
                        "pending_teneur": 50,
                        "declared_teneur": 30,
                        "objective": {"target_mj": 200, "penalty": 10},
                    },
                ],
            },
            {
                "main": main_base,
                "sectors": [],
                "categories": [
                    {
                        "code": "CONV",
                        "available_balance": 150,
                        "pending_teneur": 70,
                        "declared_teneur": 50,
                        "objective": {"target_mj": 300, "penalty": 15},
                    },
                    {
                        "code": "ANN2",
                        "available_balance": 50,
                        "pending_teneur": 20,
                        "declared_teneur": 10,
                        "objective": {"target_mj": 100, "penalty": 5},
                    },
                ],
            },
        ]

        result = ObjectiveService.aggregate_objectives(objectives)

        self.assertEqual(len(result["categories"]), 2)  # CONV and ANN2

        # Find CONV category
        conv_category = next((c for c in result["categories"] if c["code"] == "CONV"), None)
        self.assertIsNotNone(conv_category)
        self.assertEqual(conv_category["available_balance"], 250)  # 100 + 150
        self.assertEqual(conv_category["objective"]["target_mj"], 500)  # 200 + 300

    def test_aggregate_objectives_handles_none_objective_values(self):
        """Test aggregate_objectives handles None values in objective dict."""
        main_base = {
            "available_balance": 100,
            "target": 200,
            "pending_teneur": 50,
            "declared_teneur": 30,
            "penalty": 10,
            "energy_basis": 1000,
            "target_percent": 0.1,
        }
        objectives = [
            {
                "main": main_base,
                "sectors": [
                    {
                        "code": "ESSENCE",
                        "available_balance": 100,
                        "pending_teneur": 50,
                        "declared_teneur": 30,
                        "objective": {"target_mj": None, "penalty": None},
                    },
                ],
                "categories": [],
            },
            {
                "main": main_base,
                "sectors": [
                    {
                        "code": "ESSENCE",
                        "available_balance": 120,
                        "pending_teneur": 60,
                        "declared_teneur": 40,
                        "objective": {"target_mj": 200, "penalty": 10},
                    },
                ],
                "categories": [],
            },
        ]

        result = ObjectiveService.aggregate_objectives(objectives)

        essence_sector = next((s for s in result["sectors"] if s["code"] == "ESSENCE"), None)
        self.assertEqual(essence_sector["objective"]["target_mj"], 200)  # Only the non-None value
        self.assertEqual(essence_sector["objective"]["penalty"], 10)

    def test_aggregate_objectives_does_not_mutate_input(self):
        """Test aggregate_objectives does not mutate the input list."""
        original_value = 100
        main_data = {
            "available_balance": original_value,
            "target": 0,
            "pending_teneur": 0,
            "declared_teneur": 0,
            "penalty": 0,
            "energy_basis": 0,
            "target_percent": 0.1,
        }
        sector_data = {
            "code": "ESSENCE",
            "available_balance": original_value,
            "pending_teneur": 0,
            "declared_teneur": 0,
            "objective": {"target_mj": original_value, "penalty": 0},
        }
        objectives = [
            {
                "main": main_data,
                "sectors": [sector_data],
                "categories": [],
            },
        ]

        ObjectiveService.aggregate_objectives(objectives)

        # Original should not be mutated
        self.assertEqual(objectives[0]["main"]["available_balance"], original_value)
        self.assertEqual(objectives[0]["sectors"][0]["available_balance"], original_value)


class ObjectiveServiceAggregateItemsTest(TestCase):
    """Unit tests for ObjectiveService._aggregate_items() method."""

    def test_aggregate_items_adds_new_item_to_empty_dict(self):
        """Test _aggregate_items adds new item when aggregated dict is empty."""
        items = [{"code": "ESSENCE", "available_balance": 100, "pending_teneur": 50, "declared_teneur": 30}]
        aggregated = {}
        balance_keys = ["available_balance", "pending_teneur", "declared_teneur"]
        objective_keys = []

        ObjectiveService._aggregate_items(items, aggregated, balance_keys, objective_keys)

        self.assertIn("ESSENCE", aggregated)
        self.assertEqual(aggregated["ESSENCE"]["available_balance"], 100)

    def test_aggregate_items_sums_balance_keys_for_existing_code(self):
        """Test _aggregate_items sums balance keys when code already exists."""
        aggregated = {"ESSENCE": {"code": "ESSENCE", "available_balance": 100, "pending_teneur": 50, "declared_teneur": 30}}
        items = [{"code": "ESSENCE", "available_balance": 50, "pending_teneur": 25, "declared_teneur": 15}]
        balance_keys = ["available_balance", "pending_teneur", "declared_teneur"]
        objective_keys = []

        ObjectiveService._aggregate_items(items, aggregated, balance_keys, objective_keys)

        self.assertEqual(aggregated["ESSENCE"]["available_balance"], 150)  # 100 + 50
        self.assertEqual(aggregated["ESSENCE"]["pending_teneur"], 75)  # 50 + 25
        self.assertEqual(aggregated["ESSENCE"]["declared_teneur"], 45)  # 30 + 15

    def test_aggregate_items_sums_objective_keys(self):
        """Test _aggregate_items sums objective keys when present."""
        aggregated = {
            "ESSENCE": {
                "code": "ESSENCE",
                "available_balance": 100,
                "objective": {"target_mj": 200, "penalty": 10},
            }
        }
        items = [
            {
                "code": "ESSENCE",
                "available_balance": 50,
                "objective": {"target_mj": 100, "penalty": 5},
            }
        ]
        balance_keys = ["available_balance"]
        objective_keys = ["target_mj", "penalty"]

        ObjectiveService._aggregate_items(items, aggregated, balance_keys, objective_keys)

        self.assertEqual(aggregated["ESSENCE"]["objective"]["target_mj"], 300)  # 200 + 100
        self.assertEqual(aggregated["ESSENCE"]["objective"]["penalty"], 15)  # 10 + 5

    def test_aggregate_items_initializes_none_objective_key_to_zero(self):
        """Test _aggregate_items initializes None objective key to 0 before adding."""
        aggregated = {
            "ESSENCE": {
                "code": "ESSENCE",
                "available_balance": 100,
                "objective": {"target_mj": None, "penalty": None},
            }
        }
        items = [
            {
                "code": "ESSENCE",
                "available_balance": 50,
                "objective": {"target_mj": 100, "penalty": 5},
            }
        ]
        balance_keys = ["available_balance"]
        objective_keys = ["target_mj", "penalty"]

        ObjectiveService._aggregate_items(items, aggregated, balance_keys, objective_keys)

        self.assertEqual(aggregated["ESSENCE"]["objective"]["target_mj"], 100)  # 0 + 100
        self.assertEqual(aggregated["ESSENCE"]["objective"]["penalty"], 5)  # 0 + 5


class ObjectiveServiceCalculateGlobalObjectiveTest(TestCase):
    """Unit tests for ObjectiveService.calculate_global_objective() method."""

    @patch.object(ObjectiveService, "get_global_objective_and_penalty")
    @patch.object(ObjectiveService, "_calcule_penalty")
    def test_calculate_global_objective_sums_sector_values(self, mock_penalty, mock_global):
        """Test calculate_global_objective sums available_balance, pending_teneur, declared_teneur from all sectors."""
        mock_global.return_value = (1_000_000, 100, 0.1)
        mock_penalty.return_value = 0

        objective_per_sector = [
            {"saved_emissions": 10.0, "pending_saved_emissions": 5.0, "declared_saved_emissions": 3.0},
            {"saved_emissions": 15.0, "pending_saved_emissions": 6.0, "declared_saved_emissions": 4.0},
        ]
        elec_category = {"available_balance": 0, "pending_teneur": 0, "declared_teneur": 0}

        result = ObjectiveService.calculate_global_objective(objective_per_sector, elec_category, Mock(), 10_000_000)

        expected_available = 25.0
        expected_pending = 11.0
        expected_declared = 7.0

        self.assertEqual(result["available_balance"], expected_available)
        self.assertEqual(result["pending_teneur"], expected_pending)
        self.assertEqual(result["declared_teneur"], expected_declared)

    @patch.object(ObjectiveService, "get_global_objective_and_penalty")
    @patch.object(ObjectiveService, "_calcule_penalty")
    def test_calculate_global_objective_combines_biofuel_and_elec(self, mock_penalty, mock_global):
        """Test calculate_global_objective combines biofuel and elec contributions."""
        mock_global.return_value = (0, 0, 0)
        mock_penalty.return_value = 0

        objective_per_sector = [
            {
                "saved_emissions": 2.0,
                "pending_saved_emissions": 1.0,
                "declared_saved_emissions": 0.5,
            }
        ]
        elec_category = {"available_balance": 100_000, "pending_teneur": 50_000, "declared_teneur": 20_000}

        result = ObjectiveService.calculate_global_objective(objective_per_sector, elec_category, Mock(), 10_000_000)

        # Result should include both biofuel (already in tCO2) and elec (with elec conversion)
        biofuel_balance = 2.0
        elec_balance = ObjectiveService.apply_elec_ghg_conversion(100_000)
        self.assertEqual(result["available_balance"], biofuel_balance + elec_balance)

    @patch.object(ObjectiveService, "get_global_objective_and_penalty")
    @patch.object(ObjectiveService, "_calcule_penalty")
    def test_calculate_global_objective_calls_penalty_with_tco2_values(self, mock_penalty, mock_global):
        """Test calculate_global_objective calls _calcule_penalty with tCO2=True and aggregated tCO2 teneur."""
        mock_global.return_value = (1_000_000, 120, 0.12)
        mock_penalty.return_value = 42

        objective_per_sector = [
            {"saved_emissions": 8.0, "pending_saved_emissions": 2.0, "declared_saved_emissions": 1.0},
            {"saved_emissions": 3.0, "pending_saved_emissions": 0.5, "declared_saved_emissions": 0.5},
        ]
        elec_category = {"available_balance": 100_000, "pending_teneur": 50_000, "declared_teneur": 10_000}

        ObjectiveService.calculate_global_objective(objective_per_sector, elec_category, Mock(), 10_000_000)

        args = mock_penalty.call_args[0]
        kwargs = mock_penalty.call_args[1]

        self.assertEqual(args[0], 120)
        expected_teneur = (2.0 + 0.5) + (1.0 + 0.5)
        expected_teneur += ObjectiveService.apply_elec_ghg_conversion(50_000)
        expected_teneur += ObjectiveService.apply_elec_ghg_conversion(10_000)
        self.assertAlmostEqual(args[1], expected_teneur)
        self.assertEqual(args[2], ObjectiveService.apply_ghg_conversion(1_000_000))
        self.assertTrue(kwargs["tCO2"])


class ObjectiveServiceGetElecCategoryTest(TestCase):
    """Unit tests for ObjectiveService.get_elec_category() method."""

    @patch("tiruert.services.objective.ElecBalanceService.calculate_balance")
    def test_get_elec_category_returns_formatted_category(self, mock_balance):
        """Test get_elec_category returns properly formatted elec category."""
        mock_balance.return_value = {
            "available_balance": 100,
            "pending_teneur": 50,
            "declared_teneur": 30,
        }

        result = ObjectiveService.get_elec_category(Mock(), 1, "2025-01-01")

        self.assertEqual(result["code"], ElecOperation.SECTOR)
        self.assertEqual(result["unit"], "mj")
        self.assertIn("objective", result)
        self.assertIsNone(result["objective"]["target_mj"])
        self.assertIsNone(result["objective"]["penalty"])


class ObjectiveServiceAddElecSectorObjectivesTest(TestCase):
    """Unit tests for ObjectiveService.add_elec_sector_objectives() method."""

    @patch("tiruert.services.objective.ElecBalanceService.calculate_balance_per_sector")
    def test_add_elec_sector_objectives_merges_matching_sector_balances(self, mock_balance):
        mock_balance.return_value = {
            "ESSENCE": {
                "available_balance": 100,
                "pending_teneur": 40,
                "declared_teneur": 60,
            },
            "GAZOLE": {
                "available_balance": 100,
                "pending_teneur": 10,
                "declared_teneur": 20,
            },
        }
        objective_per_sector = [
            {
                "code": "ESSENCE",
                "available_balance": 1_000,
                "pending_teneur": 100,
                "declared_teneur": 200,
            },
            {
                "code": "GAZOLE",
                "available_balance": 2_000,
                "pending_teneur": 300,
                "declared_teneur": 400,
            },
        ]

        result = ObjectiveService.add_elec_teneur_to_objectives_per_sector(objective_per_sector, Mock(), 1, "2025-01-01")

        self.assertEqual(result[0]["pending_teneur"], 140)
        self.assertEqual(result[0]["declared_teneur"], 260)
        self.assertEqual(result[0]["available_balance"], 1100)
        self.assertEqual(result[1]["pending_teneur"], 310)
        self.assertEqual(result[1]["declared_teneur"], 420)
        self.assertEqual(result[1]["available_balance"], 2100)
        mock_balance.assert_called_once()

    @patch("tiruert.services.objective.ElecBalanceService.calculate_balance_per_sector")
    def test_add_elec_sector_objectives_returns_unchanged_when_no_elec_balance(self, mock_balance):
        mock_balance.return_value = {}
        objective_per_sector = [
            {
                "code": "ESSENCE",
                "available_balance": 1_000,
                "pending_teneur": 100,
                "declared_teneur": 200,
            }
        ]

        result = ObjectiveService.add_elec_teneur_to_objectives_per_sector(objective_per_sector, Mock(), 1, "2025-01-01")

        self.assertEqual(result, objective_per_sector)

    @patch("tiruert.services.objective.ElecBalanceService.calculate_balance_per_sector")
    def test_add_elec_sector_objectives_recalculates_penalty_with_elec_teneur(self, mock_balance):
        mock_balance.return_value = {
            "GAZOLE": {
                "available_balance": 0,
                "pending_teneur": 100_000,
                "declared_teneur": 200_000,
            }
        }
        objective_per_sector = [
            {
                "code": "GAZOLE",
                "available_balance": 2_000,
                "pending_teneur": 300_000,
                "declared_teneur": 400_000,
                "objective": {
                    "target_mj": 1_000_000,
                    "target_type": Objective.REACH,
                    "penalty": 30_000,
                    "penalty_rate": 100,
                    "target_percent": 0.1,
                },
            }
        ]

        result = ObjectiveService.add_elec_teneur_to_objectives_per_sector(objective_per_sector, Mock(), 1, "2025-01-01")

        # Teneur is increased by elec values
        self.assertEqual(result[0]["pending_teneur"], 400_000)
        self.assertEqual(result[0]["declared_teneur"], 600_000)

        # New total teneur matches target => penalty should be recalculated to 0
        self.assertEqual(result[0]["objective"]["penalty"], 0)


class ObjectiveServiceBuildObjectivesResultTest(TestCase):
    """Unit tests for ObjectiveService.build_objectives_result() method."""

    @patch.object(ObjectiveService, "calculate_energy_basis")
    @patch.object(ObjectiveService, "get_balances_for_objectives_calculation")
    @patch.object(ObjectiveService, "calculate_objectives_and_penalties")
    @patch.object(ObjectiveService, "get_elec_category")
    @patch.object(ObjectiveService, "add_elec_teneur_to_objectives_per_sector")
    @patch.object(ObjectiveService, "calculate_global_objective")
    def test_build_objectives_result_uses_biofuel_only_sectors_for_global_objective(
        self,
        mock_global_objective,
        mock_add_elec_to_sectors,
        mock_get_elec_category,
        mock_calculate_objectives,
        mock_get_balances,
        mock_energy_basis,
    ):
        mock_energy_basis.return_value = 10_000_000
        mock_get_balances.return_value = ({}, {})

        objective_per_category = []
        objective_per_sector = [
            {
                "code": "ESSENCE",
                "available_balance": 1_000,
                "pending_teneur": 100,
                "declared_teneur": 50,
            }
        ]
        mock_calculate_objectives.side_effect = [objective_per_category, objective_per_sector]

        elec_category = {
            "available_balance": 300,
            "pending_teneur": 40,
            "declared_teneur": 20,
        }
        mock_get_elec_category.return_value = elec_category

        def merge_elec_sector_values(sectors, *_args):
            merged_sectors = [sector.copy() for sector in sectors]
            merged_sectors[0]["available_balance"] += elec_category["available_balance"]
            merged_sectors[0]["pending_teneur"] += elec_category["pending_teneur"]
            merged_sectors[0]["declared_teneur"] += elec_category["declared_teneur"]
            return merged_sectors

        mock_add_elec_to_sectors.side_effect = merge_elec_sector_values
        mock_global_objective.return_value = {"available_balance": 123, "unit": "tCO2"}

        result = ObjectiveService.build_objectives_result(
            Mock(),
            Mock(),
            Mock(),
            Mock(),
            entity_id=1,
            period_start=date(2025, 1, 1),
            year=2025,
        )

        global_sectors_arg = mock_global_objective.call_args[0][0]
        self.assertEqual(global_sectors_arg[0]["available_balance"], 1_000)
        self.assertEqual(global_sectors_arg[0]["pending_teneur"], 100)
        self.assertEqual(global_sectors_arg[0]["declared_teneur"], 50)

        self.assertEqual(result["sectors"][0]["available_balance"], 1_300)
        self.assertEqual(result["sectors"][0]["pending_teneur"], 140)
        self.assertEqual(result["sectors"][0]["declared_teneur"], 70)


class ObjectiveServiceCalculateObjectivesAndPenaltiesTest(TestCase):
    """Unit tests for ObjectiveService.calculate_objectives_and_penalties() method."""

    def test_skips_capped_category_objective_when_no_operations_for_category(self):
        balance = {}

        objective = Mock(
            customs_category="CONV",
            target_type=Objective.CAP,
            target=0.1,
            penalty=100,
        )
        objectives = Mock()
        objectives.exists.return_value = True
        objectives.__iter__ = Mock(return_value=iter([objective]))

        objective_queryset = Mock()
        objective_queryset.filter.return_value = objectives

        result = ObjectiveService.calculate_objectives_and_penalties(
            balance,
            objective_queryset,
            Objective.BIOFUEL_CATEGORY,
            energy_basis=1_000_000,
        )

        self.assertEqual(result, [])

    def test_keeps_reach_category_objective_when_no_operations_for_category(self):
        balance = {}

        objective = Mock(
            customs_category="CONV",
            target_type=Objective.REACH,
            target=0.1,
            penalty=100,
        )
        objectives = Mock()
        objectives.exists.return_value = True
        objectives.__iter__ = Mock(return_value=iter([objective]))

        objective_queryset = Mock()
        objective_queryset.filter.return_value = objectives

        result = ObjectiveService.calculate_objectives_and_penalties(
            balance,
            objective_queryset,
            Objective.BIOFUEL_CATEGORY,
            energy_basis=1_000_000,
        )

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["code"], "CONV")

    def _make_mock_queryset(self, objectives):
        """Build a mock queryset that iterates over the given objectives."""
        mock_filtered_qs = Mock()
        mock_filtered_qs.exists.return_value = bool(objectives)
        mock_filtered_qs.__iter__ = Mock(return_value=iter(objectives))
        mock_qs = Mock()
        mock_qs.filter.return_value = mock_filtered_qs
        return mock_qs

    def test_category_without_target_type_is_present_with_null_values(self):
        """Objective with empty target_type is included in results with null target_mj and target_type."""
        mock_objective = Mock()
        mock_objective.customs_category = "OTHER"
        mock_objective.target_type = ""  # blank in DB = unconstrained objective
        mock_objective.target = None
        mock_objective.penalty = None

        balance = {
            "OTHER": {
                "available_balance": 2_141_281_059.45,
                "pending_teneur": 0.0,
                "declared_teneur": 0.0,
                "unit": "mj",
            }
        }

        result = ObjectiveService.calculate_objectives_and_penalties(
            balance,
            self._make_mock_queryset([mock_objective]),
            Objective.BIOFUEL_CATEGORY,
            energy_basis=10_000_000,
        )

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["code"], "OTHER")
        self.assertIsNone(result[0]["objective"]["target_mj"])
        self.assertIsNone(result[0]["objective"]["target_type"])
        self.assertIsNone(result[0]["objective"]["target_percent"])

    def test_category_without_target_type_and_no_operations_is_still_present(self):
        """Unconstrained objective with no operations (balance empty) is still included in results."""
        mock_objective = Mock()
        mock_objective.customs_category = "OTHER"
        mock_objective.target_type = ""
        mock_objective.target = None
        mock_objective.penalty = None

        result = ObjectiveService.calculate_objectives_and_penalties(
            {},  # no operations for this category
            self._make_mock_queryset([mock_objective]),
            Objective.BIOFUEL_CATEGORY,
            energy_basis=10_000_000,
        )

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["code"], "OTHER")
        self.assertIsNone(result[0]["objective"]["target_mj"])
        self.assertIsNone(result[0]["objective"]["target_type"])


class ObjectiveServiceGetBalancesForObjectivesCalculationTest(TestCase):
    """Unit tests for ObjectiveService.get_balances_for_objectives_calculation() method."""

    @patch("tiruert.services.objective.BalanceService.calculate_balance")
    def test_get_balances_returns_category_and_sector_balances(self, mock_balance):
        """Test get_balances_for_objectives_calculation returns both balances."""
        mock_balance.side_effect = [{"category": "data"}, {"sector": "data"}]

        result = ObjectiveService.get_balances_for_objectives_calculation(Mock(), 1, 2025)

        self.assertEqual(len(result), 2)
        self.assertEqual(mock_balance.call_count, 2)

    @patch("tiruert.services.objective.BalanceService.calculate_balance")
    def test_get_balances_calls_balance_service_with_correct_params(self, mock_balance):
        """Test get_balances_for_objectives_calculation calls BalanceService correctly."""
        mock_balance.return_value = {}
        mock_operations = Mock()
        entity_id = 42

        ObjectiveService.get_balances_for_objectives_calculation(mock_operations, entity_id, 2025)

        # Should be called twice: once for category, once for sector
        self.assertEqual(mock_balance.call_count, 2)

        # First call for category
        first_call = mock_balance.call_args_list[0]
        self.assertEqual(first_call[0][0], mock_operations)
        self.assertEqual(first_call[0][1], entity_id)
        self.assertEqual(first_call[0][2], "customs_category")
        self.assertEqual(first_call[0][3], "mj")

        # Second call for sector
        second_call = mock_balance.call_args_list[1]
        self.assertEqual(second_call[0][2], "sector")


class ObjectiveServiceCalculateEnergyBasisTest(TestCase):
    """Unit tests for ObjectiveService.calculate_energy_basis() method."""

    def setUp(self):
        """Set up test data for energy basis calculations."""
        from core.models import Entity
        from tiruert.models import FossilFuel, FossilFuelCategory, FossilFuelConsiderationRate

        # Create entity
        self.entity = Entity.objects.create(name="Test Entity")

        # Create fossil fuel categories
        self.category_essence = FossilFuelCategory.objects.create(name="Essence")
        self.category_gazole = FossilFuelCategory.objects.create(name="Gazole")

        # Create fossil fuels
        self.fuel_essence = FossilFuel.objects.create(
            label="Essence SP95",
            nomenclature="ES95",
            fuel_category=self.category_essence,
            pci_litre=32.0,
            pci_kg=43.0,
            iricc_liable=True,
        )
        self.fuel_gazole = FossilFuel.objects.create(
            label="Gazole B7",
            nomenclature="GO",
            fuel_category=self.category_gazole,
            pci_litre=36.0,
            pci_kg=45.0,
            iricc_liable=True,
        )

        # Create consideration rates for 2025
        FossilFuelConsiderationRate.objects.create(
            fuel=self.fuel_essence,
            consideration_rate=0.9,
            year=2025,  # 90%
        )
        FossilFuelConsiderationRate.objects.create(
            fuel=self.fuel_gazole,
            consideration_rate=0.95,
            year=2025,  # 95%
        )

    def test_calculate_energy_basis_with_single_mac(self):
        """Test calculate_energy_basis with a single MAC entry."""
        from tiruert.models import MacFossilFuel

        # Create MAC: 1000 L * 32 MJ/L * 1 (no consideration rate for 2024) = 32000 MJ
        MacFossilFuel.objects.create(
            fuel=self.fuel_essence,
            operator=self.entity,
            volume=1000,  # L
            period=1,
            year=2024,
            start_date="2024-01-01",
            end_date="2024-01-31",
        )

        queryset = MacFossilFuel.objects.filter(year=2024)
        result = ObjectiveService.calculate_energy_basis(queryset, year=2024)

        # 1000 L * 32 MJ/L * 1 (default) = 32000 MJ
        self.assertEqual(result, 32000)

    def test_calculate_energy_basis_with_consideration_rate(self):
        """Test calculate_energy_basis applies consideration rate correctly."""
        from tiruert.models import MacFossilFuel

        # Create MAC: 1000 L * 32 MJ/L * 0.9 = 28800 MJ
        MacFossilFuel.objects.create(
            fuel=self.fuel_essence,
            operator=self.entity,
            volume=1000,
            period=1,
            year=2025,
            start_date="2025-01-01",
            end_date="2025-01-31",
        )

        queryset = MacFossilFuel.objects.filter(year=2025)
        result = ObjectiveService.calculate_energy_basis(queryset, year=2025)

        # 1000 L * 32 MJ/L * 0.9 = 28800 MJ
        self.assertEqual(result, 28800)

    def test_calculate_energy_basis_uses_only_the_requested_year(self):
        """Rates from other years must not add extra energy."""
        from tiruert.models import FossilFuelConsiderationRate, MacFossilFuel

        FossilFuelConsiderationRate.objects.create(fuel=self.fuel_essence, consideration_rate=0.5, year=2024)
        MacFossilFuel.objects.create(
            fuel=self.fuel_essence,
            operator=self.entity,
            volume=1000,
            period=1,
            year=2025,
            start_date="2025-01-01",
            end_date="2025-01-31",
        )

        self.assertEqual(ObjectiveService.calculate_energy_basis(MacFossilFuel.objects.all(), year=2025), 28800)

    def test_calculate_energy_basis_uses_the_rate_of_each_fuel(self):
        """Fuels in the same category use their own consideration rate."""
        from tiruert.models import FossilFuel, FossilFuelConsiderationRate, MacFossilFuel

        other_fuel = FossilFuel.objects.create(
            label="Essence SP98", nomenclature="ES98", fuel_category=self.category_essence, pci_litre=32, iricc_liable=True
        )
        FossilFuelConsiderationRate.objects.create(fuel=other_fuel, consideration_rate=0.8, year=2025)
        for fuel in (self.fuel_essence, other_fuel):
            MacFossilFuel.objects.create(
                fuel=fuel,
                operator=self.entity,
                volume=1000,
                period=1,
                year=2025,
                start_date="2025-01-01",
                end_date="2025-01-31",
            )

        macs = MacFossilFuel.objects.all()
        self.assertEqual(ObjectiveService.calculate_energy_basis(macs, year=2025), 54400)
        self.assertEqual(ObjectiveService.calculate_energy_basis(macs.filter(fuel=self.fuel_essence), year=2025), 28800)
        self.assertEqual(ObjectiveService.calculate_energy_basis(macs.filter(fuel=other_fuel), year=2025), 25600)

    def test_calculate_energy_basis_with_zero_rate(self):
        """A zero consideration rate produces zero energy for the fuel."""
        from tiruert.models import FossilFuelConsiderationRate, MacFossilFuel

        FossilFuelConsiderationRate.objects.filter(fuel=self.fuel_essence, year=2025).update(consideration_rate=0)
        MacFossilFuel.objects.create(
            fuel=self.fuel_essence,
            operator=self.entity,
            volume=1000,
            period=1,
            year=2025,
            start_date="2025-01-01",
            end_date="2025-01-31",
        )

        self.assertEqual(ObjectiveService.calculate_energy_basis(MacFossilFuel.objects.all(), year=2025), 0)

    def test_calculate_energy_basis_defaults_to_full_rate_when_year_is_missing(self):
        """A missing consideration rate for the requested year defaults to 100%."""
        from tiruert.models import MacFossilFuel

        for fuel in (self.fuel_essence, self.fuel_gazole):
            MacFossilFuel.objects.create(
                fuel=fuel,
                operator=self.entity,
                volume=1000,
                period=1,
                year=2026,
                start_date="2026-01-01",
                end_date="2026-01-31",
            )

        self.assertEqual(ObjectiveService.calculate_energy_basis(MacFossilFuel.objects.all(), year=2026), 68000)

    def test_calculate_energy_basis_with_null_rate(self):
        """A null rate makes the complete energy basis unavailable."""
        from tiruert.models import FossilFuelConsiderationRate, MacFossilFuel

        FossilFuelConsiderationRate.objects.create(fuel=self.fuel_essence, consideration_rate=None, year=2026)
        MacFossilFuel.objects.create(
            fuel=self.fuel_essence,
            operator=self.entity,
            volume=1000,
            period=1,
            year=2026,
            start_date="2026-01-01",
            end_date="2026-01-31",
        )
        MacFossilFuel.objects.create(
            fuel=self.fuel_gazole,
            operator=self.entity,
            volume=1000,
            period=1,
            year=2026,
            start_date="2026-01-01",
            end_date="2026-01-31",
        )

        self.assertIsNone(ObjectiveService.calculate_energy_basis(MacFossilFuel.objects.all(), year=2026))

    @patch("tiruert.services.objective.DeclarationPeriodService.get_current_declaration_year", return_value=2027)
    def test_zero_rate_preserves_objectives_and_cap(self, _mock_year):
        """A zero consideration rate preserves objectives and cap calculations."""
        from tiruert.models import FossilFuelConsiderationRate, MacFossilFuel

        FossilFuelConsiderationRate.objects.create(fuel=self.fuel_essence, consideration_rate=0, year=2027)
        mac = MacFossilFuel.objects.create(
            fuel=self.fuel_essence,
            operator=self.entity,
            volume=1000,
            period=1,
            year=2027,
            start_date="2027-01-01",
            end_date="2027-01-31",
        )
        category_objective = Objective.objects.create(
            type=Objective.BIOFUEL_CATEGORY, customs_category="CONV", year=2027, target_type=Objective.CAP, target=0.1
        )
        sector_objective = Objective.objects.create(
            type=Objective.SECTOR, fuel_category=self.category_essence, year=2027, target_type=Objective.REACH, target=0.1
        )
        self.assertEqual(ObjectiveService.calculate_target_for_specific_category("CONV", self.entity.id), 0)

        category_balance = {"CONV": {"pending_teneur": 0, "declared_teneur": 0}}
        categories = ObjectiveService.calculate_objectives_and_penalties(
            category_balance, Objective.objects.filter(pk=category_objective.pk), Objective.BIOFUEL_CATEGORY, energy_basis=0
        )
        self.assertEqual(categories[0]["objective"]["target_mj"], 0)

        sectors = ObjectiveService.calculate_objectives_and_penalties(
            {},
            Objective.objects.filter(pk=sector_objective.pk),
            Objective.SECTOR,
            mac_queryset=MacFossilFuel.objects.filter(pk=mac.pk),
            year=2027,
        )
        self.assertEqual(sectors[0]["objective"]["target_mj"], 0)

    @patch("tiruert.services.objective.DeclarationPeriodService.get_current_declaration_year", return_value=2025)
    def test_calculate_target_for_specific_category_returns_none_without_cap(self, _mock_year):
        """A missing capped objective is not a calculation failure."""
        self.assertIsNone(ObjectiveService.calculate_target_for_specific_category("CONV", self.entity.id))

    @patch("tiruert.services.objective.DeclarationPeriodService.get_current_declaration_year", return_value=2025)
    def test_calculate_target_for_specific_category_raises_when_energy_basis_is_missing(self, _mock_year):
        """A capped objective cannot be checked when its energy basis is unavailable."""
        Objective.objects.create(
            type=Objective.BIOFUEL_CATEGORY, customs_category="CONV", year=2025, target_type=Objective.CAP, target=0.1
        )

        with self.assertRaises(ValidationError) as context:
            ObjectiveService.calculate_target_for_specific_category("CONV", self.entity.id)

        self.assertIn("assiette énergétique", str(context.exception.detail))

    @patch("tiruert.services.objective.DeclarationPeriodService.get_current_declaration_year", return_value=2025)
    def test_calculate_target_for_specific_category_raises_when_cap_target_is_missing(self, _mock_year):
        """A capped objective without a target cannot be checked."""
        from tiruert.models import MacFossilFuel

        Objective.objects.create(
            type=Objective.BIOFUEL_CATEGORY, customs_category="CONV", year=2025, target_type=Objective.CAP, target=None
        )
        MacFossilFuel.objects.create(
            fuel=self.fuel_essence,
            operator=self.entity,
            volume=1000,
            period=1,
            year=2025,
            start_date="2025-01-01",
            end_date="2025-01-31",
        )

        with self.assertRaises(ValidationError) as context:
            ObjectiveService.calculate_target_for_specific_category("CONV", self.entity.id)

        self.assertIn("cible n'est pas renseignée", str(context.exception.detail))

    def test_calculate_energy_basis_for_maritime_fuel(self):
        """Test maritime MACs use the Maritime category PCI in MJ/L."""
        from tiruert.models import FossilFuel, FossilFuelCategory, MacFossilFuel

        maritime_category = FossilFuelCategory.objects.create(name="Maritime")
        maritime_fuel = FossilFuel.objects.create(
            label="Fioul lourd Maritime",
            nomenclature="FOL_maritime",
            fuel_category=maritime_category,
            pci_litre=36.0,
            iricc_liable=True,
        )
        MacFossilFuel.objects.create(
            fuel=maritime_fuel,
            operator=self.entity,
            volume=100,
            period=1,
            year=2025,
            start_date="2025-01-01",
            end_date="2025-01-31",
        )

        result = ObjectiveService.calculate_energy_basis(MacFossilFuel.objects.filter(year=2025), year=2025)

        self.assertEqual(result, 3600)

    def test_calculate_energy_basis_with_empty_queryset(self):
        """Test calculate_energy_basis returns None for empty queryset."""
        from tiruert.models import MacFossilFuel

        queryset = MacFossilFuel.objects.filter(year=9999)  # No data
        result = ObjectiveService.calculate_energy_basis(queryset, year=9999)

        self.assertIsNone(result)

    def test_calculate_energy_basis_accepts_kg_with_pci_kg(self):
        """Accept mass units and apply the correct pci_kg value."""
        from tiruert.models import MacFossilFuel

        for unit in ["L", "kg"]:
            MacFossilFuel.objects.create(
                fuel=self.fuel_essence,
                operator=self.entity,
                volume=1000,
                unit=unit,
                period=202401,
                year=2024,
                start_date="2024-01-01",
                end_date="2024-01-31",
            )
        queryset = MacFossilFuel.objects.filter(year=2024)
        # 1000 L * 32 MJ/L * 1 (default) = 32000 MJ
        # 1000 kg * 43 MJ/kg * 1 (default) = 43000 MJ
        # Total = 75000 MJ
        self.assertEqual(ObjectiveService.calculate_energy_basis(queryset, year=2024), 75000)
        # Only liters
        self.assertEqual(ObjectiveService.calculate_energy_basis(queryset.filter(unit="L"), year=2024), 32000)
        # Only kilos
        self.assertEqual(ObjectiveService.calculate_energy_basis(queryset.filter(unit="kg"), year=2024), 43000)

    def test_calculate_energy_basis_excludes_non_iricc_fuels_in_all_units(self):
        """Non-IRICC MACs are stored but neither counted nor rejected by the unit guard."""
        from tiruert.models import FossilFuel, MacFossilFuel

        excluded_fuel = FossilFuel.objects.create(
            label="Excluded fuel", nomenclature="EXCLUDED", iricc_liable=False, pci_litre=1000
        )
        for fuel, unit in [(self.fuel_essence, "L"), (excluded_fuel, "L"), (excluded_fuel, "kg")]:
            MacFossilFuel.objects.create(
                fuel=fuel,
                operator=self.entity,
                volume=1000,
                unit=unit,
                period=202401,
                year=2024,
                start_date="2024-01-01",
                end_date="2024-01-31",
            )
        queryset = MacFossilFuel.objects.filter(year=2024)
        self.assertEqual(ObjectiveService.calculate_energy_basis(queryset, year=2024), 32000)
        self.assertIsNone(ObjectiveService.calculate_energy_basis(queryset.filter(fuel=excluded_fuel), year=2024))

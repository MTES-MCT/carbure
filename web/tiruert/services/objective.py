from datetime import datetime, time

from django.db import models
from django.utils.timezone import make_aware
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from tiruert.models import MacFossilFuel, Objective
from tiruert.models.elec_operation import ElecOperation
from tiruert.services.balance import BalanceService
from tiruert.services.declaration_period import DeclarationPeriodService
from tiruert.services.elec_balance import ElecBalanceService
from tiruert.services.energy import tco2_from_mj
from tiruert.services.teneur import GHG_REFERENCE_RED_II


class ObjectiveService:
    @staticmethod
    def calculate_energy_basis(mac_queryset, year=None):
        """
        Calculate the energy basis (from fossil fuels mac), used for all objectives calculations
        E_nt = ∑(Volume MaC x PCI relatif x Taux de prise en compte relatif)
        Uses pci_kg for MACs with unit="kg" and pci_litre for MACs with unit="L"
        """
        if year is None:
            year = DeclarationPeriodService.get_current_declaration_year()

        energy_queryset = mac_queryset.alias(
            applicable_rate=models.FilteredRelation(
                "fuel__consideration_rates", condition=models.Q(fuel__consideration_rates__year=year)
            )
        ).annotate(
            energy=models.F("volume")
            * models.Case(
                models.When(unit=MacFossilFuel.KG, then=models.F("fuel__pci_kg")),
                models.When(unit=MacFossilFuel.L, then=models.F("fuel__pci_litre")),
                default=models.F("fuel__pci_litre"),
                output_field=models.FloatField(),
            )
            * models.Case(
                models.When(
                    applicable_rate__year=year,
                    then=models.F("applicable_rate__consideration_rate"),
                ),
                default=1,
                output_field=models.FloatField(),
            )
        )

        result = energy_queryset.aggregate(
            total=models.Sum("energy"),
            missing_rate=models.Count(
                "applicable_rate__pk",
                filter=models.Q(applicable_rate__year=year, applicable_rate__consideration_rate__isnull=True),
            ),
        )

        if result["missing_rate"]:
            return None

        return result["total"]  # (MJ)

    @staticmethod
    def calculate_objectives_and_penalties(
        balance, objective_queryset, objective_type, energy_basis=None, mac_queryset=None, year=None
    ):
        """
        Calculate objectives per category or sector.

        For SECTOR type: if mac_queryset is provided, calculates sector-specific energy basis
        for each sector based on its fuel_category.

        For BIOFUEL_CATEGORY type: uses the provided global energy_basis.

        Args:
            balance: Dict of balances per category/sector
            objective_queryset: Queryset of objectives
            objective_type: Type of objective (SECTOR or BIOFUEL_CATEGORY)
            energy_basis: Global energy basis (required for BIOFUEL_CATEGORY)
            mac_queryset: Queryset of MacFossilFuel (optional, for SECTOR with per-sector energy basis)
            year: Year for calculation (required if mac_queryset provided)

        Returns:
            List of objectives (only existing ones) with balances and energy basis
        """
        # Initialize balance structure
        for key in balance:
            balance[key]["code"] = key
            balance[key]["objective"] = {
                "target_mj": None,
                "target_type": None,
                "penalty": None,
                "target_percent": None,
            }
            # Initialize energy_basis field for sectors
            if objective_type == Objective.SECTOR:
                balance[key]["energy_basis"] = 0

        objectives = objective_queryset.filter(type=objective_type)
        if not objectives.exists():
            return []

        keys_with_objective = set()

        # Calculate objectives
        for objective in objectives:
            # Determine balance key based on objective type
            if objective_type == Objective.BIOFUEL_CATEGORY:
                key = objective.customs_category
            elif objective_type == Objective.SECTOR:
                key = objective.fuel_category.name.upper()
            else:
                continue

            has_operations_for_key = key in balance

            # For capped objectives per category, only return categories with operations.
            if (
                objective_type == Objective.BIOFUEL_CATEGORY
                and objective.target_type == Objective.CAP
                and not has_operations_for_key
            ):
                continue

            if key not in balance:
                # No operations for this objective key: initialize an empty balance entry
                balance[key] = {
                    "code": key,
                    "available_balance": 0,
                    "pending_teneur": 0,
                    "declared_teneur": 0,
                    "unit": "mj",
                    "objective": {
                        "target_mj": None,
                        "target_type": None,
                        "penalty": None,
                        "target_percent": None,
                    },
                }
                if objective_type == Objective.SECTOR:
                    balance[key]["energy_basis"] = 0

            # Calculate energy basis for this objective
            if objective_type == Objective.SECTOR and mac_queryset:
                # Sector-specific energy basis: filter MAC by fuel_category
                sector_macs = mac_queryset.filter(fuel__fuel_category__name=objective.fuel_category.name)
                objective_energy_basis = ObjectiveService.calculate_energy_basis(sector_macs, year=year)
                if objective_energy_basis is not None:
                    balance[key]["energy_basis"] = objective_energy_basis
            else:
                # Use global energy basis
                objective_energy_basis = energy_basis

            if objective_energy_basis is None:
                continue

            keys_with_objective.add(key)

            # No target type means unconstrained objective like "OTHER": keep None values from initialization
            if not objective.target_type:
                continue

            # Calculate target and penalty using appropriate energy basis
            target = ObjectiveService._calculate_target_for_objective(objective.target, objective_energy_basis)
            penalty_amount = ObjectiveService._calcule_penalty(
                objective.penalty,
                balance[key]["pending_teneur"] + balance[key]["declared_teneur"],
                target,
            )

            balance[key]["objective"] = {
                "target_mj": target,
                "target_type": objective.target_type,
                "penalty": penalty_amount,
                "penalty_rate": objective.penalty,
                "target_percent": objective.target,
            }

        # Return only balance entries for existing objectives
        return [item for item in balance.values() if item["code"] in keys_with_objective]

    @staticmethod
    def get_elec_category(elec_operations, entity_id, date_from):
        elec_category = ElecBalanceService.calculate_balance(elec_operations, entity_id, date_from)

        elec_category["code"] = ElecOperation.SECTOR
        elec_category["unit"] = "mj"

        elec_category["objective"] = {
            "target_mj": None,
            "target_type": None,
            "penalty": None,
            "target_percent": None,
        }

        return elec_category

    @staticmethod
    def add_elec_teneur_to_objectives_per_sector(biofuel_objective_per_sector, elec_ops, entity_id, date_from_dt):
        elec_balance_per_sector = ElecBalanceService.calculate_balance_per_sector(elec_ops, entity_id, date_from_dt)
        objective_per_sector = [sector.copy() for sector in biofuel_objective_per_sector]

        for sector_objective in objective_per_sector:
            sector = sector_objective["code"]
            elec_balance = elec_balance_per_sector.get(sector)

            if not elec_balance:
                continue

            sector_objective["pending_teneur"] += elec_balance["pending_teneur"]
            sector_objective["declared_teneur"] += elec_balance["declared_teneur"]
            sector_objective["available_balance"] += elec_balance["available_balance"]

            # Recalculate penalty now that elec teneur has been added
            obj = sector_objective.get("objective", {})
            penalty_rate = obj.get("penalty_rate")
            target_mj = obj.get("target_mj")
            if penalty_rate and target_mj:
                total_teneur_sector = sector_objective["pending_teneur"] + sector_objective["declared_teneur"]
                sector_objective["objective"]["penalty"] = ObjectiveService._calcule_penalty(
                    penalty_rate, total_teneur_sector, target_mj
                )

        return objective_per_sector

    @staticmethod
    def get_global_objective_and_penalty(objective_queryset, energy_basis):
        """
        Calculate the global objective of CO2 emissions reduction
        """
        objective = objective_queryset.filter(type=Objective.MAIN).values("target", "penalty").first()
        target = (
            ObjectiveService._calculate_target_for_objective(objective["target"], energy_basis)
            if objective and objective["target"] is not None
            else 0
        )
        penalty = objective["penalty"] if objective else 0
        target_percent = objective["target"] if objective else 0
        return target, penalty, target_percent

    @staticmethod
    def apply_ghg_conversion(value):
        # Convert MJ to tCO2 using the GHG reference for RED II
        return tco2_from_mj(value, GHG_REFERENCE_RED_II)  # tCO2

    @staticmethod
    def apply_elec_ghg_conversion(value):
        return tco2_from_mj(value, ElecOperation.EMISSION_RATE_PER_MJ)  # tCO2

    @staticmethod
    def calculate_global_objective(objective_per_sector, elec_category, objectives, energy_basis):
        """
        Calculate the global objective by aggregating sector balances and applying GHG conversions.

        Returns:
            dict: Global objective with available_balance, target, pending_teneur, declared_teneur,
                  unit, target_percent, energy_basis, and penalty.
        """
        # Get global objective target and penalty from objectives
        global_objective_target, global_objective_penalty, global_objective_target_percent = (
            ObjectiveService.get_global_objective_and_penalty(objectives, energy_basis)
        )

        # Sum sector values
        biofuel_pending_teneur = sum(sector.get("pending_saved_emissions", 0) for sector in objective_per_sector)
        biofuel_declared_teneur = sum(sector.get("declared_saved_emissions", 0) for sector in objective_per_sector)
        biofuel_available_balance = sum(sector.get("saved_emissions", 0) for sector in objective_per_sector)

        # Apply GHG conversions for elec
        elec_available_balance = ObjectiveService.apply_elec_ghg_conversion(elec_category["available_balance"])
        elec_pending_teneur = ObjectiveService.apply_elec_ghg_conversion(elec_category["pending_teneur"])
        elec_declared_teneur = ObjectiveService.apply_elec_ghg_conversion(elec_category["declared_teneur"])

        # Build global objective
        global_objective = {
            "available_balance": biofuel_available_balance + elec_available_balance,
            "target": ObjectiveService.apply_ghg_conversion(global_objective_target),
            "pending_teneur": biofuel_pending_teneur + elec_pending_teneur,
            "declared_teneur": biofuel_declared_teneur + elec_declared_teneur,
            "unit": "tCO2",
            "target_percent": global_objective_target_percent,
            "energy_basis": energy_basis,
        }

        # Calculate penalty
        penalty = ObjectiveService._calcule_penalty(
            global_objective_penalty,
            global_objective["pending_teneur"] + global_objective["declared_teneur"],
            global_objective["target"],
            tCO2=True,
        )
        global_objective["penalty"] = penalty

        return global_objective

    @staticmethod
    def aggregate_objectives(objectives_list: list[dict]) -> dict:
        """
        Aggregate a list of objectives results into a single aggregated result.

        Args:
            objectives_list: List of objectives dicts with keys 'main', 'sectors', 'categories'

        Returns:
            Aggregated objectives dict with same structure
        """
        if not objectives_list:
            return None

        # Initialize aggregated structures
        aggregated_main = {
            "available_balance": 0,
            "target": 0,
            "pending_teneur": 0,
            "declared_teneur": 0,
            "unit": "tCO2",
            "target_percent": None,
            "penalty": 0,
            "energy_basis": 0,
        }
        aggregated_sectors = {}
        aggregated_categories = {}

        # Keys to sum in main
        main_sum_keys = ["available_balance", "target", "pending_teneur", "declared_teneur", "penalty", "energy_basis"]
        # Keys to sum in sectors/categories
        balance_sum_keys = ["pending_teneur", "declared_teneur", "available_balance", "energy_basis"]
        objective_sum_keys = ["target_mj", "penalty"]

        for objectives in objectives_list:
            # Aggregate main
            for key in main_sum_keys:
                if key in objectives["main"]:
                    aggregated_main[key] += objectives["main"][key]

            # Take first non-None target_percent
            if aggregated_main["target_percent"] is None and objectives["main"].get("target_percent") is not None:
                aggregated_main["target_percent"] = objectives["main"]["target_percent"]

            # Aggregate sectors
            ObjectiveService._aggregate_items(
                objectives["sectors"], aggregated_sectors, balance_sum_keys, objective_sum_keys
            )

            # Aggregate categories
            ObjectiveService._aggregate_items(
                objectives["categories"], aggregated_categories, balance_sum_keys, objective_sum_keys
            )

        return {
            "main": aggregated_main,
            "sectors": list(aggregated_sectors.values()),
            "categories": list(aggregated_categories.values()),
        }

    @staticmethod
    def _aggregate_items(items: list[dict], aggregated: dict, balance_keys: list, objective_keys: list):
        """
        Aggregate a list of sector or category items into the aggregated dict.
        """
        for item in items:
            code = item["code"]
            if code not in aggregated:
                aggregated[code] = item.copy()
                if "objective" in item and item["objective"]:
                    aggregated[code]["objective"] = item["objective"].copy()
            else:
                # Sum balance keys
                for key in balance_keys:
                    if key in item:
                        aggregated[code][key] += item[key]

                # Sum objective keys
                if "objective" in item and item["objective"]:
                    for key in objective_keys:
                        if item["objective"].get(key) is not None:
                            if aggregated[code]["objective"].get(key) is None:
                                aggregated[code]["objective"][key] = 0
                            aggregated[code]["objective"][key] += item["objective"][key]

    @staticmethod
    def build_objectives_result(objectives, macs, operations, elec_ops, entity_id, period_start, year):
        """
        Core computation of objectives from pre-built querysets.
        Returns the dict {'main', 'sectors', 'categories'} or None if energy_basis is missing.

        Args:
            objectives: Queryset of Objective for the given year
            macs: Queryset of MacFossilFuel for the given entity/year
            operations: Queryset of Operation (already filtered)
            elec_ops: Queryset of ElecOperation (already filtered)
            entity_id: ID of the entity
            period_start: Start of the declaration period for teneur (date object)
            year: Declaration year (int or str)
        """
        # 1. Calculate "assiette" used for objectives calculation (global, for categories and main objective)
        energy_basis = ObjectiveService.calculate_energy_basis(macs, year=year)
        if energy_basis is None:
            return None

        # 2. Calculate the balances per category and sector
        period_start_dt = make_aware(datetime.combine(period_start, time.min))
        balance_per_category, balance_per_sector = ObjectiveService.get_balances_for_objectives_calculation(
            operations, entity_id, year
        )

        # 3. Calculate the objectives per category (using global energy_basis)
        objective_per_category = ObjectiveService.calculate_objectives_and_penalties(
            balance_per_category,
            objectives,
            Objective.BIOFUEL_CATEGORY,
            energy_basis=energy_basis,
        )

        # 4. Calculate the objectives per sector (using sector-specific energy_basis)
        biofuel_objective_per_sector = ObjectiveService.calculate_objectives_and_penalties(
            balance_per_sector,
            objectives,
            Objective.SECTOR,
            mac_queryset=macs,
            year=year,
        )

        # 5. Calculate elec category
        elec_category = ObjectiveService.get_elec_category(elec_ops, entity_id, period_start_dt)

        # 6. Merge elec operations attributed to other sectors
        merged_objective_per_sector = ObjectiveService.add_elec_teneur_to_objectives_per_sector(
            biofuel_objective_per_sector, elec_ops, entity_id, period_start_dt
        )

        # 7. Calculate the global objective (aggregated from sectors + elec)
        global_objective = ObjectiveService.calculate_global_objective(
            biofuel_objective_per_sector, elec_category, objectives, energy_basis
        )

        return {
            "main": global_objective,
            "sectors": merged_objective_per_sector,
            "categories": [*objective_per_category, elec_category],
        }

    @staticmethod
    def get_balances_for_objectives_calculation(operations, entity_id, declaration_year=None):
        balance_per_category = BalanceService.calculate_balance(
            operations, entity_id, "customs_category", "mj", declaration_year=declaration_year
        )
        balance_per_sector = BalanceService.calculate_balance(
            operations, entity_id, "sector", "mj", declaration_year=declaration_year
        )

        return balance_per_category, balance_per_sector

    @staticmethod
    def _get_capped_objectives(year):
        """
        Get capped objectives for the given year
        Only for 'customs_category' objectives ('sector' and 'main' not handled for now)
        """
        return Objective.objects.filter(year=year, target_type=Objective.CAP, type=Objective.BIOFUEL_CATEGORY)

    @staticmethod
    def _calculate_target_for_objective(target, energy_basis):
        """
        Calculate the target for the given objective
        """
        if target is None or energy_basis is None:
            return 0
        return energy_basis * target  # MJ

    @staticmethod
    def calculate_target_for_specific_category(customs_category, entity_id):
        """
        Calculate the objective target for a specific customs category
        """
        # 1. Get the capped objective for the given year and customs category
        year = DeclarationPeriodService.get_current_declaration_year()
        capped_objectives = ObjectiveService._get_capped_objectives(year)
        objective = capped_objectives.filter(customs_category=customs_category).first()
        if not objective:
            return None

        # 2. Calculate "assiette" used for objectives calculations
        macs = MacFossilFuel.objects.filter(operator_id=entity_id, year=year)
        energy_basis = ObjectiveService.calculate_energy_basis(macs, year)
        if energy_basis is None:
            raise serializers.ValidationError(
                {"teneur": [_("Impossible de vérifier l'objectif plafonné : l'assiette énergétique est indisponible.")]}
            )

        if objective.target is None:
            raise serializers.ValidationError(
                {"teneur": [_("Impossible de vérifier l'objectif plafonné : sa cible n'est pas renseignée.")]}
            )

        # 3. Calculate the target objective for the customs category
        target = ObjectiveService._calculate_target_for_objective(objective.target, energy_basis)  # MJ
        return target

    @staticmethod
    def _calcule_penalty(penalty, teneur, target, tCO2=False):
        """
        Calculate the penalty for the given objective
        If tCO2 is True, the penalty is in c€/tCO2
        - teneur is in tCO2
        - target is in tCO2
        If tCO2 is False, the penalty is in c€/GJ
        - teneur is in MJ (need to convert to GJ)
        - target is in MJ (need to convert to GJ)
        """
        if not penalty or not target:
            return 0

        if teneur < target:
            diff = target - teneur
            diff = diff / 1000 if not tCO2 else diff
            penalty_amount = diff * penalty
            return penalty_amount
        else:
            return 0

from decimal import Decimal
from types import SimpleNamespace

from django.test import SimpleTestCase, TestCase
from rest_framework.exceptions import ValidationError

from core.models import MatierePremiere
from tiruert.models import Operation, TiruertDebt
from tiruert.services.debt import DebtService
from tiruert.services.declaration_period import DeclarationPeriodService
from tiruert.tests.debt_utils import DebtTestMixin


class DebtServiceGetOpenDebtsTest(DebtTestMixin, TestCase):
    def test_returns_only_open_volume_debts_of_the_entity_oldest_first(self):
        """Closed debts, TCO2 debts and debts of other entities are ignored; order is created_at then id."""
        lot = self.create_lot()
        other_lot = self.create_lot(entity=self.other_entity)
        first = self.create_debt(lot, 100)
        second = self.create_debt(lot, 70)
        self.create_debt(other_lot, 30, entity=self.other_entity)
        TiruertDebt.objects.create(
            type=TiruertDebt.TCO2,
            value=5,
            entity=self.entity,
            biofuel=self.biofuel,
            customs_category=MatierePremiere.CONV,
            lot=lot,
        )
        self.assertEqual([debt.id for debt in DebtService.get_open_debts(self.entity.id)], [first.id, second.id])

        self.repay([{"id": lot.id, "volume": 100}])

        self.assertEqual([debt.id for debt in DebtService.get_open_debts(self.entity.id)], [second.id])

    def test_filters_by_biofuel_and_customs_category(self):
        """The optional biofuel and customs category narrow the result."""
        lot = self.create_lot()
        debt = self.create_debt(lot, 100)

        self.assertEqual(list(DebtService.get_open_debts(self.entity.id, self.biofuel.id, MatierePremiere.CONV)), [debt])
        self.assertEqual(list(DebtService.get_open_debts(self.entity.id, customs_category=MatierePremiere.IXA)), [])
        self.assertEqual(list(DebtService.get_open_debts(self.entity.id, biofuel_id=self.biofuel.id + 1000)), [])


class DebtServiceSummarizeTest(DebtTestMixin, TestCase):
    def test_sums_remaining_by_biofuel_and_category_for_the_entity_only(self):
        """Remaining volumes are summed per (biofuel, customs_category), other entities are excluded."""
        lot = self.create_lot()
        other_lot = self.create_lot(entity=self.other_entity)
        self.create_debt(lot, 300)
        self.create_debt(lot, 200)
        self.create_debt(other_lot, 999, entity=self.other_entity)
        self.repay([{"id": lot.id, "volume": 120.5}])

        with self.assertNumQueries(2):
            summary = DebtService.summarize_open_debts(self.entity.id)

        self.assertEqual(len(summary), 1)
        self.assertEqual(summary[0]["biofuel"], self.biofuel)
        self.assertEqual(summary[0]["customs_category"], MatierePremiere.CONV)
        self.assertEqual(summary[0]["remaining_volume"], 379.5)

    def test_returns_nothing_without_open_debt(self):
        """No open debt gives an empty summary."""
        self.assertEqual(DebtService.summarize_open_debts(self.entity.id), [])

    def test_summary_truncates_tco2_repayments_before_calculating_balance(self):
        """A repayment below one cent does not yet reduce the displayed balance."""
        lot = self.create_lot()
        debt = TiruertDebt.objects.create(
            type=TiruertDebt.TCO2,
            value=0.01,
            entity=self.entity,
            biofuel=self.biofuel,
            customs_category=MatierePremiere.CONV,
            lot=lot,
        )
        operation = Operation.objects.create(
            type=Operation.DEBT_REPAYMENT,
            status=Operation.VALIDATED,
            debited_entity=self.entity,
            biofuel=self.biofuel,
            customs_category=MatierePremiere.CONV,
            renewable_energy_share=1,
            debt=debt,
        )
        rate = 94 - 0.004 * 1_000_000 / (100 * lot.biofuel.pci_litre)
        operation.details.create(lot=lot, volume=100, emission_rate_per_mj=rate)
        annotated = TiruertDebt.objects.with_remaining().get(id=debt.id)
        self.assertAlmostEqual(annotated.repaid, 0.004)
        self.assertAlmostEqual(annotated.remaining, 0.01)
        with self.assertNumQueries(2):
            summary = DebtService.summarize_open_debts(self.entity.id)
        self.assertEqual(summary[0]["remaining_tco2"], 0.01)
        self.assertEqual(summary[0]["remaining_volume"], 0)


class TCO2DebtPrecisionTest(DebtTestMixin, TestCase):
    def setUp(self):
        self.lot = self.create_lot(volume=200_000)

    def create_tco2_debt(self, value):
        return TiruertDebt.objects.create(
            type=TiruertDebt.TCO2,
            value=value,
            entity=self.entity,
            biofuel=self.biofuel,
            customs_category=MatierePremiere.CONV,
            lot=self.lot,
        )

    def add_repayment(self, debt, amount):
        volume = 100_000
        rate = 94 - amount * 1_000_000 / (volume * self.biofuel.pci_litre * self.biofuel.renewable_energy_share)
        operation = Operation.objects.create(
            type=Operation.DEBT_REPAYMENT,
            status=Operation.VALIDATED,
            debited_entity=self.entity,
            biofuel=self.biofuel,
            customs_category=MatierePremiere.CONV,
            renewable_energy_share=self.biofuel.renewable_energy_share,
            debt=debt,
        )
        operation.details.create(lot=self.lot, volume=volume, emission_rate_per_mj=rate)

    def test_debt_remains_open_when_truncated_repayment_is_below_value(self):
        """A repayment of 2.469 tCO2 counts as 2.46 against a debt of 2.47."""
        debt = self.create_tco2_debt(2.47)
        self.add_repayment(debt, 2.469)

        self.assertEqual(list(DebtService.get_open_debts(self.entity.id, debt_type=TiruertDebt.TCO2)), [debt])
        self.assertEqual(DebtService.summarize_open_debts(self.entity.id)[0]["remaining_tco2"], 0.01)

    def test_partial_repayments_are_summed_before_truncation(self):
        """Two 0.006 tCO2 repayments count as 0.01, not as zero."""
        debt = self.create_tco2_debt(0.02)
        self.add_repayment(debt, 0.006)
        self.assertEqual(DebtService.summarize_open_debts(self.entity.id)[0]["remaining_tco2"], 0.02)

        self.add_repayment(debt, 0.006)
        self.assertEqual(DebtService.summarize_open_debts(self.entity.id)[0]["remaining_tco2"], 0.01)


class TCO2DebtPrecisionPlanningTest(SimpleTestCase):
    def test_allocation_uses_displayed_remaining_amount(self):
        """Allocate 0.01 tCO2 when the displayed remaining debt is 0.01."""
        debt = SimpleNamespace(id=1, value=2.47, repaid=2.469, remaining=0.01)
        plans, applied, _ = DebtService._allocate_tco2([debt], {1: (Decimal("100"), Decimal("0.0001"))})

        self.assertEqual(plans, [(debt, {1: 100.0})])
        self.assertEqual(applied[1], Decimal("0.01"))
        self.assertEqual(DebtService._tco2_repayment_totals([debt], applied), (Decimal("0.01"), Decimal(0)))

    def test_simulation_totals_truncate_the_combined_repayments(self):
        """A new repayment combines with the previously accrued fraction."""
        debt = SimpleNamespace(id=1, value=0.02, repaid=0.006, remaining=0.02)
        result = DebtService._tco2_repayment_totals([debt], {1: Decimal("0.006")})

        self.assertEqual(result, (Decimal("0.01"), Decimal("0.01")))


class DebtServiceSplitLotsBetweenDebtsTest(SimpleTestCase):
    split = staticmethod(DebtService._split_lots_between_debts)

    def test_a_lot_covering_a_debt_exactly_is_used_up(self):
        """A lot equal to the debt goes entirely to it and the next debt takes the next lot."""
        self.assertEqual(self.split({1: 100, 2: 50}, {10: 100, 11: 50}), {10: {1: 100}, 11: {2: 50}})

    def test_a_lot_is_split_between_two_debts(self):
        """The leftover of a lot is used by the next debt before moving on to the next lot."""
        self.assertEqual(
            self.split({1: 250, 2: 250}, {10: 300, 11: 200}),
            {10: {1: 250, 2: 50}, 11: {2: 200}},
        )

    def test_a_debt_is_filled_by_several_lots(self):
        """Several lots are combined, in order, to fill one debt."""
        self.assertEqual(self.split({1: 30, 2: 40, 3: 50}, {10: 100}), {10: {1: 30, 2: 40, 3: 30}})

    def test_debts_left_without_volume_are_omitted(self):
        """Debts beyond the volume of the lots get no entry (partial repayment)."""
        self.assertEqual(self.split({1: 120}, {10: 100, 11: 80, 12: 60}), {10: {1: 100}, 11: {1: 20}})

    def test_surplus_volume_of_the_lots_is_ignored(self):
        """The lots volume above the total debt is not allocated."""
        self.assertEqual(self.split({1: 100, 2: 100}, {10: 50}), {10: {1: 50}})

    def test_nothing_to_split(self):
        """No lot or no debt gives an empty split."""
        self.assertEqual(self.split({}, {10: 100}), {})
        self.assertEqual(self.split({1: 100}, {}), {})

    def test_float_residue_does_not_leave_a_phantom_remainder(self):
        """0.3 - 0.1 is 0.19999999999999998 in floats: volumes are still allocated as 0.1 then 0.2."""
        self.assertEqual(self.split({1: 0.3}, {10: 0.1, 11: 0.2}), {10: {1: 0.1}, 11: {1: 0.2}})
        self.assertEqual(self.split({1: 0.1, 2: 0.2}, {10: 0.3}), {10: {1: 0.1, 2: 0.2}})


class DebtRepaymentCreationTest(DebtTestMixin, TestCase):
    def test_repay_spreads_volumes_oldest_debt_first_and_splits_a_lot(self):
        """Lots are consumed in order over the debts, a lot can be split between two debts."""
        lot_a = self.create_lot(1000)
        lot_b = self.create_lot(500)
        debt_1 = self.create_debt(lot_a, 300)
        debt_2 = self.create_debt(lot_a, 200)

        operations = self.repay([{"id": lot_a.id, "volume": 250}, {"id": lot_b.id, "volume": 250}])

        self.assertEqual(len(operations), 2)
        first, second = operations
        self.assertEqual(first.debt_id, debt_1.id)
        self.assertEqual(second.debt_id, debt_2.id)
        self.assertEqual(
            [operation.declaration_year for operation in operations],
            [DeclarationPeriodService.get_current_declaration_year()] * 2,
        )
        self.assertEqual({d.lot_id: d.volume for d in first.details.all()}, {lot_a.id: 250, lot_b.id: 50})
        self.assertEqual({d.lot_id: d.volume for d in second.details.all()}, {lot_b.id: 200})
        self.assertEqual(self.remaining(debt_1), 0)
        self.assertEqual(self.remaining(debt_2), 0)

    def test_repay_creates_validated_debit_operations_without_recipient(self):
        """The operation debits the entity, has no recipient and carries the biofuel renewable share."""
        lot = self.create_lot()
        self.create_debt(lot, 100)

        (operation,) = self.repay([{"id": lot.id, "volume": 100}])

        self.assertEqual(operation.type, Operation.DEBT_REPAYMENT)
        self.assertEqual(operation.status, Operation.VALIDATED)
        self.assertEqual(operation.debited_entity, self.entity)
        self.assertIsNone(operation.credited_entity)
        self.assertEqual(operation.customs_category, MatierePremiere.CONV)
        self.assertEqual(operation.biofuel, self.biofuel)
        self.assertEqual(operation.renewable_energy_share, self.biofuel.renewable_energy_share)
        self.assertEqual(operation.declaration_year, DeclarationPeriodService.get_current_declaration_year())
        self.assertEqual(operation.details.get().emission_rate_per_mj, 12.5)

    def test_repay_is_capped_to_the_remaining_debt(self):
        """Repaying more than the remaining debt is refused and nothing is created."""
        lot = self.create_lot()
        debt = self.create_debt(lot, 100)

        with self.assertRaises(ValidationError) as error:
            self.repay([{"id": lot.id, "volume": 100.01}])

        self.assertIn("volume", error.exception.detail)
        self.assertEqual(Operation.objects.filter(type=Operation.DEBT_REPAYMENT).count(), 0)
        self.assertEqual(self.remaining(debt), 100)

    def test_partial_then_full_repayment_reduces_the_remaining_volume(self):
        """`remaining` follows the repayments until the debt is closed and leaves the open debts."""
        lot = self.create_lot()
        debt = self.create_debt(lot, 300)

        self.repay([{"id": lot.id, "volume": 100.1}])
        self.assertAlmostEqual(self.remaining(debt), 199.9)
        self.assertEqual([d.id for d in DebtService.get_open_debts(self.entity.id)], [debt.id])

        self.repay([{"id": lot.id, "volume": 199.9}])
        self.assertEqual(DebtService.get_open_debts(self.entity.id).count(), 0)
        self.assertEqual(debt.repayments.count(), 2)

    def test_volume_above_the_lot_balance_is_refused(self):
        """A lot cannot be debited beyond its available balance, even if the debt is larger."""
        lot = self.create_lot(500)
        self.create_debt(lot, 1000)

        with self.assertRaises(ValidationError) as error:
            self.repay([{"id": lot.id, "volume": 600}])

        self.assertIn("volume", error.exception.detail)
        self.assertEqual(Operation.objects.filter(type=Operation.DEBT_REPAYMENT).count(), 0)

    def test_lots_of_another_entity_are_refused(self):
        """Only lots with a balance for the repaying entity can be used."""
        lot = self.create_lot()
        foreign_lot = self.create_lot(entity=self.other_entity)
        self.create_debt(lot, 100)

        with self.assertRaises(ValidationError) as error:
            self.repay([{"id": foreign_lot.id, "volume": 50}])

        self.assertIn("lot_id", error.exception.detail)
        self.assertEqual(Operation.objects.filter(type=Operation.DEBT_REPAYMENT).count(), 0)

    def test_canceled_repayment_is_ignored_in_the_remaining_volume(self):
        """A canceled repayment no longer counts, the debt is open again and the lot balance is back."""
        lot = self.create_lot()
        debt = self.create_debt(lot, 100)
        (operation,) = self.repay([{"id": lot.id, "volume": 100}])
        self.assertEqual(self.remaining(debt), 0)

        operation.status = Operation.CANCELED
        operation.save(update_fields=["status"])

        self.assertEqual(self.remaining(debt), 100)
        self.assertEqual([d.id for d in DebtService.get_open_debts(self.entity.id)], [debt.id])
        self.assertEqual(self.lot_balance(lot), 1000)

    def test_repay_without_open_debt_is_refused(self):
        """Without any open debt for the couple there is nothing to repay."""
        lot = self.create_lot()

        with self.assertRaises(ValidationError) as error:
            self.repay([{"id": lot.id, "volume": 10}])

        self.assertIn("debt", error.exception.detail)

    def test_non_positive_volume_is_refused(self):
        """Zero, negative and sub-centiliter volumes are refused."""
        lot = self.create_lot()
        self.create_debt(lot, 100)

        for volume in (0, -10, 0.004):
            with self.subTest(volume=volume), self.assertRaises(ValidationError) as error:
                self.repay([{"id": lot.id, "volume": volume}])
            self.assertIn("volume", error.exception.detail)

    def test_same_lot_given_twice_is_summed(self):
        """Duplicated lot ids are merged before checking the balance."""
        lot = self.create_lot(500)
        self.create_debt(lot, 1000)

        with self.assertRaises(ValidationError):
            self.repay(
                [{"id": lot.id, "volume": 300}, {"id": lot.id, "volume": 300}]
            )  # should raise because total volume (600) exceeds lot balance (500)

        (operation,) = self.repay([{"id": lot.id, "volume": 200}, {"id": lot.id, "volume": 100}])
        self.assertEqual([d.volume for d in operation.details.all()], [300])

    def test_float_residue_does_not_leave_an_open_debt(self):
        """Debts of 0.1 L and 0.2 L repaid by 0.1 + 0.2 L are both closed, without a residue of 1e-17 L."""
        lot = self.create_lot()
        first = self.create_debt(lot, 0.1)
        second = self.create_debt(lot, 0.2)

        operations = self.repay([{"id": lot.id, "volume": 0.1}, {"id": lot.id, "volume": 0.2}])

        self.assertEqual([op.debt_id for op in operations], [first.id, second.id])
        self.assertEqual(DebtService.get_open_debts(self.entity.id).count(), 0)
        self.assertEqual(DebtService.summarize_open_debts(self.entity.id), [])

    def test_volumes_are_truncated_to_two_decimals(self):
        """A volume with three decimals is truncated, so 100.129 L closes a debt of 100.12 L."""
        lot = self.create_lot()
        debt = self.create_debt(lot, 100.12)

        (operation,) = self.repay([{"id": lot.id, "volume": 100.129}])

        self.assertEqual(operation.details.get().volume, 100.12)
        self.assertEqual(self.remaining(debt), 0)
        self.assertEqual(DebtService.get_open_debts(self.entity.id).count(), 0)

    def test_repay_decreases_the_lot_balance(self):
        """A repayment debits the lot like any other debit."""
        lot = self.create_lot(1000)
        self.create_debt(lot, 400)
        self.assertEqual(self.lot_balance(lot), 1000)

        self.repay([{"id": lot.id, "volume": 150.25}])

        self.assertAlmostEqual(self.lot_balance(lot), 849.75)

    def test_repay_with_draft_status_creates_drafts_that_reserve_the_volume(self):
        """status=DRAFT creates DRAFT operations, the remaining debt and the lot balance decrease like for VALIDATED."""
        lot = self.create_lot(1000)
        debt = self.create_debt(lot, 300)

        operations = self.repay([{"id": lot.id, "volume": 120}], status=Operation.DRAFT)

        self.assertEqual([operation.status for operation in operations], [Operation.DRAFT])
        self.assertEqual(self.remaining(debt), 180)
        self.assertEqual(self.lot_balance(lot), 880)

    def test_draft_repayment_keeps_the_volume_checks(self):
        """A draft cannot exceed the remaining debt nor the lot balance."""
        lot = self.create_lot(500)
        self.create_debt(lot, 1000)

        for volume in (600, 1100):
            with self.subTest(volume=volume), self.assertRaises(ValidationError):
                self.repay([{"id": lot.id, "volume": volume}], status=Operation.DRAFT)
        self.assertEqual(Operation.objects.filter(type=Operation.DEBT_REPAYMENT).count(), 0)

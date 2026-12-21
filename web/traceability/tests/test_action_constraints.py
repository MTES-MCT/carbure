from decimal import Decimal

from django.db import DataError, IntegrityError, transaction
from django.test import TestCase

from traceability.factories import ActionFactory
from traceability.models import Action


class ActionQuantityConstraintTest(TestCase):
    fixtures = ["json/countries.json"]

    def test_rejects_zero_or_negative_quantity(self):
        for quantity in (Decimal("0.000"), Decimal("-1.000")):
            with self.subTest(quantity=quantity), self.assertRaises(IntegrityError), transaction.atomic():
                ActionFactory.create(quantity=quantity)


class ActionShippingDistanceConstraintTest(TestCase):
    fixtures = ["json/countries.json"]

    def test_accepts_ordered_equal_or_null_distances(self):
        for minimum, maximum in ((10, 20), (10, 10), (0, 0), (None, 20), (10, None), (None, None)):
            with self.subTest(minimum=minimum, maximum=maximum):
                action = ActionFactory.create(shipping_distance_min=minimum, shipping_distance_max=maximum)
                action.refresh_from_db()
                self.assertEqual(action.shipping_distance_min, minimum)
                self.assertEqual(action.shipping_distance_max, maximum)

    def test_rejects_minimum_greater_than_maximum_on_insert(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            ActionFactory.create(shipping_distance_min=20, shipping_distance_max=10)

    def test_rejects_negative_distances(self):
        for minimum, maximum in ((-1, None), (None, -1)):
            with (
                self.subTest(minimum=minimum, maximum=maximum),
                self.assertRaises((DataError, IntegrityError)),
                transaction.atomic(),
            ):
                ActionFactory.create(shipping_distance_min=minimum, shipping_distance_max=maximum)

    def test_rejects_minimum_greater_than_maximum_on_update(self):
        action = ActionFactory.create(shipping_distance_min=10, shipping_distance_max=20)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Action.unannotated.filter(pk=action.pk).update(shipping_distance_max=5)

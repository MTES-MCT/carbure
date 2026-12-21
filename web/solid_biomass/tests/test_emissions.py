from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock

from django.test import SimpleTestCase
from rest_framework.exceptions import ValidationError

from solid_biomass.services.emissions import get_default_emissions


class DefaultEmissionsTest(SimpleTestCase):
    def setUp(self):
        self.default = SimpleNamespace(
            distance_min=1,
            distance_max=500,
            eec=Decimal("1.1"),
            ep=Decimal("0.4"),
            etd=Decimal("3.6"),
            eu=Decimal("0.5"),
        )
        self.defaults = [self.default]
        self.material = SimpleNamespace(red_material=SimpleNamespace(ghg_defaults=Mock()))
        self.material.red_material.ghg_defaults.all.return_value = self.defaults

    def test_returns_complete_emissions_for_exact_range(self):
        self.defaults.append(SimpleNamespace(distance_min=100, distance_max=1000))

        self.assertEqual(
            get_default_emissions(self.material, 1, 500),
            {
                "eec": Decimal("1.1"),
                "ep": Decimal("0.4"),
                "etd": Decimal("3.6"),
                "eu": Decimal("0.5"),
                "el": Decimal("0"),
                "ei": Decimal("0"),
                "esca": Decimal("0"),
                "eccs": Decimal("0"),
                "eccr": Decimal("0"),
            },
        )

    def test_supports_open_ended_range(self):
        self.default.distance_min = 10000
        self.default.distance_max = None

        self.assertEqual(get_default_emissions(self.material, 10000, None)["etd"], Decimal("3.6"))

    def test_rejects_missing_defaults(self):
        for red_material in (None, self.material.red_material):
            with self.subTest(red_material=red_material):
                self.material.red_material = red_material
                self.defaults.clear()
                with self.assertRaises(ValidationError) as error:
                    get_default_emissions(self.material, 1, 500)
                self.assertEqual(set(error.exception.detail), {"material"})

    def test_rejects_range_without_exact_match(self):
        for minimum, maximum in ((1, 300), (100, 500), (1, None)):
            with self.subTest(minimum=minimum, maximum=maximum):
                with self.assertRaises(ValidationError) as error:
                    get_default_emissions(self.material, minimum, maximum)
                self.assertEqual(set(error.exception.detail), {"shipping_distance"})

    def test_rejects_ambiguous_defaults(self):
        self.defaults.append(self.default)

        with self.assertRaises(ValidationError) as error:
            get_default_emissions(self.material, 1, 500)
        self.assertEqual(
            error.exception.detail,
            {"shipping_distance": "Plusieurs valeurs d'émission de GES par défaut couvrent la distance parcourue."},
        )

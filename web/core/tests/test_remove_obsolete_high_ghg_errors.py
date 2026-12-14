from importlib import import_module

from django.apps import apps
from django.db import connection
from django.test import TestCase

from core.models import GenericError


class RemoveObsoleteHighGhgErrorsTest(TestCase):
    def test_deletes_only_high_emission_errors(self):
        obsolete_errors = ["EEC_ANORMAL_HIGH", "EP_ANORMAL_HIGH", "ETD_ANORMAL_HIGH"]
        retained_errors = [
            "EEC_ANORMAL_LOW",
            "EP_ANORMAL_LOW",
            "ETD_NO_EU_TOO_LOW",
            "OUTLIER_EEC",
            "OUTLIER_EP",
            "OUTLIER_ETD",
            "GHG_REDUC_INF_50",
        ]
        GenericError.objects.bulk_create(
            [GenericError(error=error) for error in obsolete_errors + retained_errors]
            + [GenericError(error=error, acked_by_admin=True) for error in obsolete_errors]
        )
        migration = import_module("core.migrations.0101_remove_obsolete_high_ghg_errors")

        migration.delete_obsolete_errors(apps, connection.schema_editor())

        self.assertCountEqual(GenericError.objects.values_list("error", flat=True), retained_errors)

        migration.delete_obsolete_errors(apps, connection.schema_editor())

        self.assertCountEqual(GenericError.objects.values_list("error", flat=True), retained_errors)

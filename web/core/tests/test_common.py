from tempfile import NamedTemporaryFile
from unittest import TestCase

from openpyxl import Workbook

from core.common import convert_template_row_to_formdata
from core.models import Entity


class ConvertTemplateRowToFormdataTest(TestCase):
    def test_column_names_are_case_insensitive(self):
        client = Entity(pk=1, name="Client")
        entity = Entity(entity_type=Entity.TRADER)
        prefetched_data = {"clientsbyname": {"CLIENT": client}, "depots": {}, "depotsbyname": {}, "sitesbyname": {}}
        column_names = ["volume", "client", "delivery_type", "delivery_site", "delivery_site_country"]

        for headers in (column_names, [name.upper() for name in column_names], [name.title() for name in column_names]):
            with self.subTest(headers=headers), NamedTemporaryFile(suffix=".xlsx") as file:
                workbook = Workbook()
                workbook.active.append(headers)
                workbook.active.append([100, "Client", "RFC", "Site libre", "FR"])
                workbook.save(file.name)
                workbook.close()

                rows = convert_template_row_to_formdata(entity, prefetched_data, file.name)

                self.assertEqual(1, len(rows))
                self.assertEqual(100, rows[0]["volume"])
                self.assertEqual(client.pk, rows[0]["carbure_client_id"])
                self.assertEqual("RFC", rows[0]["delivery_type"])
                self.assertEqual("Site libre", rows[0]["unknown_delivery_site"])
                self.assertEqual("FR", rows[0]["delivery_site_country_code"])

import os
from io import BytesIO
from tempfile import NamedTemporaryFile
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from openpyxl import load_workbook

from core.excel import ExcelResponse
from core.models import Entity
from core.tests_utils import setup_current_user
from h2.handlers.action import H2ActionHandler
from traceability.models import Industry


class ActionExcelTemplateViewTest(TestCase):
    def setUp(self):
        self.entity = Entity.objects.create(name="HRS", entity_type=Entity.HRS)
        setup_current_user(self, "tester@carbure.local", "Tester", "password", [(self.entity, "RW")])
        self.url = reverse("traceability-action-download-import-template")

    def test_template_requires_an_industry_serializer(self):
        with patch.object(H2ActionHandler, "excel_import_serializer_class", None):
            response = self.client.get(self.url, {"entity_id": self.entity.id, "industry": Industry.H2})

        self.assertEqual(response.status_code, 405)

    def test_download_returns_the_h2_excel_template(self):
        with patch("traceability.views.mixins.excel_template.ExcelResponse", wraps=ExcelResponse) as excel_response:
            response = self.client.get(self.url, {"entity_id": self.entity.id, "industry": Industry.H2})

        template = excel_response.call_args.args[0]
        filename = os.path.basename(template.name)
        self.assertRegex(filename, r"^lots_h2_import_template_[0-9a-f-]{36}\.xlsx$")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/vnd.ms-excel")
        self.assertEqual(response["Content-Disposition"], f'attachment; filename="{filename}"')

        workbook = load_workbook(filename=BytesIO(response.content))
        self.addCleanup(workbook.close)
        self.assertIn("Lots H2", workbook.sheetnames)

    def test_download_closes_and_removes_the_template_file(self):
        template = NamedTemporaryFile(suffix=".xlsx", delete=False)
        template.write(b"template")
        template.seek(0)
        self.addCleanup(lambda: os.path.exists(template.name) and os.unlink(template.name))
        self.addCleanup(template.close)

        with patch("traceability.views.mixins.excel_template.generate_template", return_value=template):
            response = self.client.get(self.url, {"entity_id": self.entity.id, "industry": Industry.H2})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"template")
        self.assertTrue(template.closed)
        self.assertFalse(os.path.exists(template.name))

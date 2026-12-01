import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase, override_settings
from django.test.client import BOUNDARY, MULTIPART_CONTENT, encode_multipart
from django.urls import path
from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.response import Response

from carbure.middlewares.entity import EntityMiddleware


def _echo_entity_data(request):
    data = request.data
    files = request.FILES
    if hasattr(data, "getlist"):
        data = {key: data.getlist(key) for key in data if key not in files}
    return Response(
        {
            "method": request.method,
            "entity_id": request.entity.id if request.entity else None,
            "data": data,
            "files": {
                key: [
                    {
                        "name": upload.name,
                        "size": upload.size,
                        "content": upload.read().decode(),
                        "on_disk": hasattr(upload, "temporary_file_path"),
                    }
                    for upload in files.getlist(key)
                ]
                for key in files
            },
        }
    )


@api_view(["POST", "PUT", "PATCH"])
@authentication_classes([])
@permission_classes([])
def entity_data_view(request):
    return _echo_entity_data(request)


urlpatterns = [
    path("entity-middleware/", entity_data_view),
]


class EntityMiddlewareTest(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.entity = SimpleNamespace(id=12)
        self.view = Mock(return_value=HttpResponse())
        self.middleware = EntityMiddleware(self.view)
        self.entity_lookup = patch("carbure.middlewares.entity.Entity.objects.get", return_value=self.entity)
        self.lookup = self.entity_lookup.start()
        self.addCleanup(self.entity_lookup.stop)

    def assert_rejected_before_view(self, request, status_code):
        self.view.reset_mock()
        response = self.middleware(request)
        self.assertEqual(response.status_code, status_code)
        self.view.assert_not_called()

    def test_conflicting_form_ids_are_forbidden(self):
        """Reject conflicting query and POST form entity IDs before calling the view."""
        for content_type in ("multipart/form-data", "application/x-www-form-urlencoded"):
            with self.subTest(content_type=content_type):
                if content_type == "multipart/form-data":
                    request = self.factory.post("/?entity_id=12", {"entity_id": "13"})
                else:
                    request = self.factory.post("/?entity_id=12", "entity_id=13", content_type=content_type)
                self.assert_rejected_before_view(request, status.HTTP_403_FORBIDDEN)

    def test_identical_and_single_form_or_query_ids_preserve_resolution(self):
        """Resolve the entity when IDs match or appear in only one source."""
        requests = [
            self.factory.get("/?entity_id=12"),
            self.factory.get("/?entity_id=12", content_type="application/json"),
            self.factory.post("/", {"entity_id": "12"}),
            self.factory.post("/?entity_id=12", {"entity_id": "12"}),
            self.factory.post("/?entity_id=12&entity_id=12", {"entity_id": "12"}),
            self.factory.post(
                "/?entity_id=12", "entity_id=12&entity_id=12", content_type="application/x-www-form-urlencoded"
            ),
        ]
        for request in requests:
            with self.subTest(path=request.get_full_path()):
                self.view.reset_mock()
                self.lookup.reset_mock()
                self.assertEqual(self.middleware(request).status_code, status.HTTP_200_OK)
                self.assertIs(request.entity, self.entity)
                self.lookup.assert_called_once_with(id="12")
                self.view.assert_called_once_with(request)

    def test_repeated_conflicting_query_ids_are_forbidden(self):
        """Reject conflicting repeated query IDs regardless of their order."""
        for url in ("/?entity_id=12&entity_id=13", "/?entity_id=13&entity_id=12"):
            with self.subTest(path=url):
                self.assert_rejected_before_view(self.factory.get(url), status.HTTP_403_FORBIDDEN)

    def test_repeated_conflicting_form_ids_without_query_are_forbidden(self):
        """Reject conflicting repeated form IDs even when no query ID is provided."""
        requests = [
            self.factory.post("/", {"entity_id": ["12", "13"]}),
            self.factory.post("/", "entity_id=12&entity_id=13", content_type="application/x-www-form-urlencoded"),
        ]
        for request in requests:
            with self.subTest(content_type=request.content_type):
                self.assert_rejected_before_view(request, status.HTTP_403_FORBIDDEN)

    def test_present_empty_ids_are_not_ignored(self):
        """Reject an empty ID when the other source contains a nonempty ID."""
        requests = [
            self.factory.post("/?entity_id=12", {"entity_id": ""}),
            self.factory.post("/?entity_id=", {"entity_id": "12"}),
        ]
        for request in requests:
            with self.subTest(path=request.get_full_path()):
                self.assert_rejected_before_view(request, status.HTTP_403_FORBIDDEN)

    def test_json_entity_id_is_ignored_and_body_is_not_consumed(self):
        """Resolve the query entity without consuming or interpreting the JSON body."""
        body = b'{"entity_id": 13}'
        for method in (self.factory.post, self.factory.patch):
            with self.subTest(method=method.__name__):
                request = method("/?entity_id=12", body, content_type="application/json")
                self.view.reset_mock()
                self.assertEqual(self.middleware(request).status_code, status.HTTP_200_OK)
                self.assertIs(request.entity, self.entity)
                self.view.assert_called_once_with(request)
                self.assertEqual(request.read(), body)

    def test_json_only_does_not_resolve_entity(self):
        """An entity ID present only in JSON does not resolve an entity."""
        request = self.factory.post("/", json.dumps({"entity_id": 12}), content_type="application/json")
        self.middleware(request)
        self.assertIsNone(request.entity)
        self.lookup.assert_not_called()


@override_settings(
    ROOT_URLCONF=__name__,
    MIDDLEWARE=["carbure.middlewares.entity.EntityMiddleware"],
    FILE_UPLOAD_TEMP_DIR=str(Path(__file__).resolve().parent),
)
class EntityMiddlewareIntegrationTest(SimpleTestCase):
    def setUp(self):
        self.entity = SimpleNamespace(id=12)
        lookup = patch("carbure.middlewares.entity.Entity.objects.get", return_value=self.entity)
        lookup.start()
        self.addCleanup(lookup.stop)
        view = patch(f"{__name__}._echo_entity_data", wraps=_echo_entity_data)
        self.view = view.start()
        self.addCleanup(view.stop)

    def send_form(self, method, data, multipart, query="?entity_id=12"):
        if multipart:
            body = encode_multipart(BOUNDARY, data)
            content_type = MULTIPART_CONTENT
        else:
            body = "&".join(f"{key}={value}" for key, values in data.items() for value in values)
            content_type = "application/x-www-form-urlencoded"
        return self.client.generic(method, f"/entity-middleware/{query}", body, content_type=content_type)

    def test_form_conflicts_are_rejected_before_drf_view(self):
        """Reject conflicting form IDs before invoking the DRF view."""
        for multipart in (False, True):
            for values in (["13"], ["13", "12"], ["12", "13"], [""]):
                with self.subTest(multipart=multipart, values=values):
                    self.view.reset_mock()
                    response = self.send_form("POST", {"entity_id": values}, multipart)
                    self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
                    self.view.assert_not_called()

    def test_form_fields_remain_available_to_drf(self):
        """Preserve form fields for DRF across supported methods and encodings."""
        for method in ("POST", "PUT", "PATCH"):
            for multipart in (False, True):
                for query in ("?entity_id=12", ""):
                    with self.subTest(method=method, multipart=multipart, query=query):
                        data = {"entity_id": ["12", "12"], "label": ["first", "second"]}
                        response = self.send_form(method, data, multipart, query=query)
                        self.assertEqual(response.status_code, status.HTTP_200_OK)
                        self.assertEqual(response.json()["data"], data)
                        self.assertEqual(response.json()["method"], method)
                        expected_id = 12 if query or method == "POST" else None
                        self.assertEqual(response.json()["entity_id"], expected_id)

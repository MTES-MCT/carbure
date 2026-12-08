# test with : python web/manage.py test entity.api.registration.tests_add_company.EntityRegistrationAddCompanyTest --keepdb

import datetime
from unittest.mock import patch

from django.core import mail
from django.core.cache import cache
from django.forms.models import model_to_dict
from django.http import HttpRequest
from django.test import TestCase
from django.urls import reverse
from requests.exceptions import Timeout
from rest_framework import serializers, status
from rest_framework.throttling import ScopedRateThrottle

from biomethane.models import BiomethaneProductionUnit
from core.models import Department, Entity, EntityCertificate, Pays, UserRights, UserRightsRequests
from core.tests_utils import assert_object_contains_data, setup_current_user
from entity.factories.entity import EntityFactory
from entity.services.enable_entity import enable_entity
from entity.views.registration.add_company import EntityCompanySerializer, add_company_view
from solid_biomass.models import EnergyInstallation
from transactions.factories.certificate import GenericCertificateFactory


class EntityRegistrationAddCompanyTest(TestCase):
    def setUp(self):
        self.country = Pays.objects.create(code_pays="FR", name="France", name_en="France")
        self.cpo = Entity.objects.create(name="CPO", entity_type=Entity.CPO, has_elec=True)

        self.user = setup_current_user(
            self,
            "tester@carbure.local",
            "Tester",
            "gogogo",
        )
        self.certificate = GenericCertificateFactory.create()
        self.entity_data = model_to_dict(
            EntityFactory.build(entity_type=Entity.PRODUCER), exclude=["id", "parent_entity", "closed_at"]
        )
        self.entity_data["registered_country"] = "FR"

    def test_register_company(self):
        GenericCertificateFactory.create(
            certificate_id="EU-ISCC-Cert-PL123-12345678",
            certificate_type="ISCC",
            valid_from=datetime.date(2020, 1, 1),
            valid_until=datetime.date(2021, 1, 1),
        )
        params = {
            **self.entity_data,
            "certificate_id": "EU-ISCC-Cert-PL123-12345678",
            "certificate_type": "ISCC",
        }

        response = self.client.post(
            reverse("api-entity-registration-add-company"),
            params,
        )
        # # check new entity created

        assert response.status_code == 200
        entity = Entity.objects.get(legal_name=params["legal_name"], registration_id=params["registration_id"])
        assert entity.registered_address == params["registered_address"]
        assert not BiomethaneProductionUnit.objects.filter(producer=entity).exists()

        # check certificate created
        entity_certificate = EntityCertificate.objects.get(
            certificate__certificate_id=params["certificate_id"], entity=entity
        )
        assert entity.id == entity_certificate.entity.id
        assert entity.default_certificate == params["certificate_id"]

        # duplicated company name error
        response = self.client.post(
            reverse("api-entity-registration-add-company"),
            self.entity_data,
        )
        assert response.status_code == 400
        data = response.json()
        assert "name" in data

        # UserRightRequest created with status PENDING
        right_request = UserRightsRequests.objects.get(user=self.user, entity=entity)
        assert right_request is not None

        # # When entity is enabled
        assert entity.is_enabled is False
        fake_request = HttpRequest()
        fake_request.user = self.user
        enable_entity(entity, fake_request)

        ## right request should be accepted
        right_request.refresh_from_db()
        assert right_request.status == "ACCEPTED"

        ## user rights should be created
        user_right = UserRights.objects.get(entity=entity, user=self.user)
        assert user_right is not None

        ## entity should be enabled
        entity.refresh_from_db()
        assert entity.is_enabled is True

    def test_rights_request_failure_rolls_back_company(self):
        with patch(
            "entity.views.registration.add_company.UserRightsRequests.objects.create", side_effect=RuntimeError("failure")
        ):
            with self.assertLogs("django.request", level="ERROR"):
                with self.assertRaises(RuntimeError):
                    self.client.post(reverse("api-entity-registration-add-company"), self.entity_data)

        self.assertFalse(Entity.objects.filter(name=self.entity_data["name"]).exists())

    def test_unknown_certificate_rolls_back_company(self):
        data = {**self.entity_data, "certificate_id": "unknown", "certificate_type": self.certificate.certificate_type}

        response = self.client.post(reverse("api-entity-registration-add-company"), data)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"error": "CERTIFICATE_NOT_FOUND"})
        self.assertFalse(Entity.objects.filter(name=data["name"]).exists())

    @patch("entity.views.registration.add_company.fetch_company_preview")
    def test_register_producer_creates_installation_from_siret(self, fetch_preview):
        department = Department.objects.create(code_dept="69", name="Rhône")
        fetch_preview.return_value = {
            "registered_address": "5 place Bellecour",
            "registered_zipcode": "69001",
            "registered_city": "Lyon",
            "registered_country": {"code_pays": "FR"},
            "department_code": "69",
            "insee_code": "69381",
        }
        for entity_type, model in [
            (Entity.BIOMETHANE_PRODUCER, BiomethaneProductionUnit),
            (Entity.SOLID_BIOMASS_ENERGY_PRODUCER, EnergyInstallation),
        ]:
            with self.subTest(entity_type=entity_type):
                data = {
                    **self.entity_data,
                    "name": entity_type,
                    "entity_type": entity_type,
                    "registered_zipcode": "75001",
                    "site_siret": "12345678900001",
                }
                response = self.client.post(reverse("api-entity-registration-add-company"), data)
                self.assertEqual(response.status_code, 200, response.content)
                entity = Entity.objects.get(name=entity_type)
                installation = model.objects.get(producer=entity)
                self.assertEqual(installation.site_siret, data["site_siret"])
                self.assertEqual(installation.address, "5 place Bellecour")
                self.assertEqual(installation.postal_code, "69001")
                self.assertEqual(installation.city, "Lyon")
                self.assertEqual(installation.country, self.country)
                if entity_type == Entity.BIOMETHANE_PRODUCER:
                    self.assertEqual(installation.department, department)
                    self.assertEqual(installation.insee_code, "69381")
                self.assertTrue(UserRightsRequests.objects.filter(user=self.user, entity=entity, status="PENDING").exists())

    @patch("entity.views.registration.add_company.fetch_company_preview")
    def test_serializer_fetches_installation_preview(self, fetch_preview):
        data = {**self.entity_data, "entity_type": Entity.BIOMETHANE_PRODUCER, "site_siret": "12345678900001"}
        fetch_preview.return_value = {"registered_city": "Lyon"}
        serializer = EntityCompanySerializer(data=data)

        self.assertTrue(serializer.is_valid(), serializer.errors)
        fetch_preview.assert_called_once_with(data["site_siret"])
        self.assertNotIn("site_siret", serializer.validated_data)
        self.assertEqual(
            serializer.validated_data["site_preview"], {"registered_city": "Lyon", "site_siret": data["site_siret"]}
        )

    def test_producers_require_valid_installation_siret(self):
        for entity_type in [Entity.BIOMETHANE_PRODUCER, Entity.SOLID_BIOMASS_ENERGY_PRODUCER]:
            for siret in [None, "", "123", "abcdefghijklmn"]:
                with self.subTest(entity_type=entity_type, siret=siret):
                    data = {**self.entity_data, "entity_type": entity_type}
                    if siret is not None:
                        data["site_siret"] = siret
                    response = self.client.post(reverse("api-entity-registration-add-company"), data)
                    self.assertEqual(response.status_code, 400)
                    self.assertIn("site_siret", response.json())
                    self.assertFalse(Entity.objects.filter(name=data["name"]).exists())

    @patch("entity.views.registration.add_company.fetch_company_preview")
    def test_unknown_installation_does_not_create_company(self, fetch_preview):
        from entity.views.registration.search_company import CompanyNotFoundError

        fetch_preview.side_effect = CompanyNotFoundError()
        data = {**self.entity_data, "entity_type": Entity.BIOMETHANE_PRODUCER, "site_siret": "12345678900001"}
        response = self.client.post(reverse("api-entity-registration-add-company"), data)
        self.assertEqual(response.status_code, 400)
        self.assertIn("site_siret", response.json())
        self.assertFalse(Entity.objects.filter(name=data["name"]).exists())

    @patch("entity.views.registration.add_company.fetch_company_preview", side_effect=Timeout())
    def test_installation_lookup_timeout_does_not_create_company(self, fetch_preview):
        data = {**self.entity_data, "entity_type": Entity.BIOMETHANE_PRODUCER, "site_siret": "12345678900001"}
        response = self.client.post(reverse("api-entity-registration-add-company"), data)
        self.assertEqual(response.status_code, 400)
        self.assertIn("site_siret", response.json())
        self.assertFalse(Entity.objects.filter(name=data["name"]).exists())

    def test_other_entity_types_do_not_create_biomethane_production_units(self):
        for postal_code in ["75001", "unknown", ""]:
            with self.subTest(postal_code=postal_code):
                data = {**self.entity_data, "name": f"Producer {postal_code!r}", "registered_zipcode": postal_code}

                response = self.client.post(
                    reverse("api-entity-registration-add-company"), data, content_type="application/json"
                )

                assert response.status_code == 200
                entity = Entity.objects.get(name=data["name"])
                assert not BiomethaneProductionUnit.objects.filter(producer=entity).exists()

    # When a company is a trader, it must have a certificate
    def test_create_foreign_entity_without_certificate_throw_error(self):
        data = {**self.entity_data, "entity_type": Entity.TRADER}
        serializer = EntityCompanySerializer()

        with self.assertRaises(serializers.ValidationError) as context:
            serializer.validate(data)

        errors = context.exception.detail
        self.assertIn("certificate_id", errors)
        self.assertIn("certificate_type", errors)

    # Certificate is not saved for cpo, airline or saf trader
    def test_create_foreign_entity_without_certificate_cpo_or_airline(self):
        allowed_entities = [Entity.AIRLINE, Entity.CPO, Entity.SAF_TRADER]

        for entity_type in allowed_entities:
            custom_data = {
                **self.entity_data,
                "name": entity_type,
                "entity_type": entity_type,
                "certificate_id": self.certificate.certificate_id,
                "certificate_type": self.certificate.certificate_type,
            }

            self.client.post(reverse("api-entity-registration-add-company"), custom_data)

            entity = Entity.objects.filter(name=entity_type).first()

            assert_object_contains_data(
                self,
                entity,
                {"default_certificate": ""},
            )


class EntityRegistrationAddCompanyThrottlingTest(TestCase):
    def setUp(self):
        self.throttle_classes_patcher = patch.object(add_company_view.cls, "throttle_classes", [ScopedRateThrottle])
        self.throttle_rates_patcher = patch.object(ScopedRateThrottle, "THROTTLE_RATES", {"add-company": "2/minute"})
        self.throttle_classes_patcher.start()
        self.throttle_rates_patcher.start()
        self.addCleanup(self.throttle_classes_patcher.stop)
        self.addCleanup(self.throttle_rates_patcher.stop)
        cache.clear()

        Pays.objects.create(code_pays="FR", name="France", name_en="France")
        setup_current_user(self, "tester@carbure.local", "Tester", "gogogo")
        self.entity_data = model_to_dict(
            EntityFactory.build(entity_type=Entity.CPO), exclude=["id", "parent_entity", "closed_at"]
        )
        self.entity_data["registered_country"] = "FR"
        self.url = reverse("api-entity-registration-add-company")

    def test_throttle_scope_is_set(self):
        self.assertEqual(add_company_view.cls.throttle_scope, "add-company")

    def test_burst_returns_429_without_creating_entity_or_sending_email(self):
        first = self.client.post(self.url, {**self.entity_data, "name": "Company One"})
        second = self.client.post(self.url, {**self.entity_data, "name": "Company Two"})
        self.assertEqual(first.status_code, status.HTTP_200_OK)
        self.assertEqual(second.status_code, status.HTTP_200_OK)

        entity_count = Entity.objects.count()
        email_count = len(mail.outbox)
        self.assertGreater(email_count, 0)

        third = self.client.post(self.url, {**self.entity_data, "name": "Company Three"})
        self.assertEqual(third.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(Entity.objects.count(), entity_count)
        self.assertFalse(Entity.objects.filter(name="Company Three").exists())
        self.assertEqual(len(mail.outbox), email_count)

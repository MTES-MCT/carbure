# test with : python web/manage.py test entity.api.registration.tests_add_company.EntityRegistrationAddCompanyTest --keepdb

import datetime
from unittest.mock import patch

from django.core import mail
from django.core.cache import cache
from django.forms.models import model_to_dict
from django.http import HttpRequest
from django.test import TestCase
from django.urls import reverse
from rest_framework import serializers, status
from rest_framework.throttling import ScopedRateThrottle

from biomethane.models import BiomethaneProductionUnit
from core.models import Department, Entity, EntityCertificate, Pays, UserRights, UserRightsRequests
from core.tests_utils import assert_object_contains_data, setup_current_user
from entity.factories.entity import EntityFactory
from entity.services.enable_entity import enable_entity
from entity.views.registration.add_company import EntityCompanySerializer, add_company_view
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

    def test_register_biomass_operator(self):
        data = {**self.entity_data, "entity_type": Entity.SOLID_BIOMASS_ENERGY_PRODUCER}

        response = self.client.post(reverse("api-entity-registration-add-company"), data)

        assert response.status_code == 200
        entity = Entity.objects.get(name=data["name"])
        assert entity.entity_type == Entity.SOLID_BIOMASS_ENERGY_PRODUCER
        assert not entity.is_enabled
        assert UserRightsRequests.objects.filter(user=self.user, entity=entity, status="PENDING").exists()

    def test_rights_request_failure_rolls_back_company(self):
        with patch(
            "entity.views.registration.add_company.UserRightsRequests.objects.create", side_effect=RuntimeError("failure")
        ):
            with self.assertRaises(RuntimeError):
                self.client.post(reverse("api-entity-registration-add-company"), self.entity_data)

        self.assertFalse(Entity.objects.filter(name=self.entity_data["name"]).exists())

    def test_register_biomethane_producer_derives_department_from_postal_code(self):
        for postal_code, code in [("01000", "01"), ("75001", "75"), ("20000", "2A"), ("20200", "2B"), ("97100", "971")]:
            with self.subTest(postal_code=postal_code):
                department = Department.objects.create(code_dept=code, name=f"Department {code}")
                data = {
                    **self.entity_data,
                    "name": f"Biomethane producer {code}",
                    "entity_type": Entity.BIOMETHANE_PRODUCER,
                    "registered_zipcode": postal_code,
                }

                response = self.client.post(reverse("api-entity-registration-add-company"), data)

                assert response.status_code == 200
                entity = Entity.objects.get(name=data["name"])
                production_unit = BiomethaneProductionUnit.objects.get(producer=entity)
                assert production_unit.department == department
                assert not entity.is_enabled
                assert UserRightsRequests.objects.filter(user=self.user, entity=entity, status="PENDING").exists()

    def test_register_biomethane_producer_requires_postal_code_with_known_department(self):
        for postal_code in [None, "", "unknown", "99000"]:
            with self.subTest(postal_code=postal_code):
                data = {**self.entity_data, "entity_type": Entity.BIOMETHANE_PRODUCER}
                data.pop("registered_zipcode", None)
                if postal_code is not None:
                    data["registered_zipcode"] = postal_code

                response = self.client.post(reverse("api-entity-registration-add-company"), data)

                assert response.status_code == 400
                assert "registered_zipcode" in response.json()
                assert not Entity.objects.filter(name=data["name"]).exists()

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

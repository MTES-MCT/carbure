from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse

from biomethane.models import BiomethaneProductionUnit
from core.models import Department, Entity, ExternalAdminRights, UserRights, UserRightsRequests
from core.tests_utils import setup_current_user
from entity.models import EntityScope
from entity.tests import TestCase
from transactions.factories.certificate import GenericCertificateFactory

FAKE_COMPANY_DATA = {
    "name": None,
    "entity_type": None,
    "activity_description": "Description of the company's activity",
    "legal_name": "Company Legal Name",
    "registered_address": "123 Example Street",
    "registered_city": "Example City",
    "registered_country_code": "FR",
    "registered_zipcode": "12345",
    "registration_id": "123456789",
    "sustainability_officer": "John Doe",
    "sustainability_officer_email": "johndoe@example.com",
    "sustainability_officer_phone_number": "+1234567890",
    "website": "https://www.example.com",
    "vat_number": "FR123456789",
    "certificate_id": "CERT123456",
    "certificate_type": "ISCC",
}


class EntityEnableSourceTest(TestCase):
    def setUp(self):
        super().setUp()

        GenericCertificateFactory.create(
            certificate_id="CERT123456",
            certificate_type="ISCC",
            valid_from="2024-01-01",
            valid_until="2124-01-01",
        )

        self.admin = Entity.objects.create(name="Admin entity", entity_type=Entity.ADMIN)
        self.elec_admin = Entity.objects.create(name="Elec Admin entity", entity_type=Entity.EXTERNAL_ADMIN)
        self.saf_admin = Entity.objects.create(name="SAF Admin entity", entity_type=Entity.EXTERNAL_ADMIN)

        ExternalAdminRights.objects.create(entity=self.elec_admin, right=ExternalAdminRights.ELEC)
        ExternalAdminRights.objects.create(entity=self.saf_admin, right=ExternalAdminRights.AIRLINE)

    def test_enable_producer(self):
        producer_user = setup_current_user(self, "user@entity.local", "Entity user", "gogogo", [])

        response = self.client.post(
            reverse("api-entity-registration-add-company"),
            {**FAKE_COMPANY_DATA, "name": "Test Producer", "entity_type": Entity.PRODUCER},
        )

        assert response.status_code == 200

        producer = Entity.objects.get(name="Test Producer")
        rights_requests = UserRightsRequests.objects.get(user=producer_user, entity=producer)

        assert rights_requests.status == "PENDING"

        # 1. try to enable producer with as an elec admin
        setup_current_user(self, "user@elec-admin.local", "Elec admin user", "gogogo", [(self.elec_admin, UserRights.ADMIN)])

        response = self.client.post(
            reverse("entity-admin-enable", kwargs={"id": producer.pk}) + f"?entity_id={self.elec_admin.pk}"
        )
        assert response.status_code == 400

        producer.refresh_from_db()
        rights_requests.refresh_from_db()

        assert producer.is_enabled is False
        assert rights_requests.status == "PENDING"
        assert UserRights.objects.filter(user=producer_user, entity=producer).count() == 0

        # 2. try to enable producer with as a saf admin
        setup_current_user(self, "user@saf-admin.local", "Saf admin user", "gogogo", [(self.saf_admin, UserRights.ADMIN)])

        response = self.client.post(
            reverse("entity-admin-enable", kwargs={"id": producer.pk}) + f"?entity_id={self.saf_admin.pk}"
        )

        assert response.status_code == 400

        producer.refresh_from_db()
        rights_requests.refresh_from_db()

        assert producer.is_enabled is False
        assert rights_requests.status == "PENDING"
        assert UserRights.objects.filter(user=producer_user, entity=producer).count() == 0

        # 3. try to enable producer with as a super admin
        setup_current_user(self, "user@admin.local", "Saf admin user", "gogogo", [(self.admin, UserRights.ADMIN)], True)

        response = self.client.post(
            reverse("entity-admin-enable", kwargs={"id": producer.pk}) + f"?entity_id={self.admin.pk}"
        )

        assert response.status_code == 200

        producer.refresh_from_db()
        rights_requests.refresh_from_db()

        assert producer.is_enabled is True
        assert rights_requests.status == "ACCEPTED"
        assert UserRights.objects.filter(user=producer_user, entity=producer).count() == 1

    def test_enable_saf_trader_as_airline_admin(self):
        trader = Entity.objects.create(name="Pending SAF trader", entity_type=Entity.SAF_TRADER, is_enabled=False)
        setup_current_user(self, "user@saf-admin.local", "SAF admin user", "gogogo", [(self.saf_admin, UserRights.ADMIN)])

        response = self.client.post(
            reverse("entity-admin-enable", kwargs={"id": trader.pk}),
            query_params={"entity_id": self.saf_admin.pk},
        )

        self.assertEqual(response.status_code, 200)
        trader.refresh_from_db()
        self.assertTrue(trader.is_enabled)


class EntityEnableDrealTest(TestCase):
    def setUp(self):
        super().setUp()
        self.nord = Department.objects.create(code_dept="59", name="Nord")
        self.paris = Department.objects.create(code_dept="75", name="Paris")
        self.dreal = Entity.objects.create(name="DREAL Hauts-de-France", entity_type=Entity.EXTERNAL_ADMIN)
        ExternalAdminRights.objects.create(entity=self.dreal, right=ExternalAdminRights.DREAL)
        EntityScope.objects.create(
            entity=self.dreal,
            content_type=ContentType.objects.get_for_model(Department),
            object_id=self.nord.pk,
        )
        self.applicant = get_user_model().objects.create_user(email="applicant@entity.local", name="Applicant")
        setup_current_user(self, "user@dreal.local", "DREAL user", "gogogo", [(self.dreal, UserRights.ADMIN)])
        self.company = Entity.objects.create(
            name="Pending producer",
            entity_type=Entity.BIOMETHANE_PRODUCER,
            is_enabled=False,
            registered_zipcode="59000",
        )
        self.right_request = UserRightsRequests.objects.create(
            user=self.applicant, entity=self.company, role=UserRights.ADMIN
        )
        self.unit = BiomethaneProductionUnit.objects.create(
            producer=self.company, name=self.company.name, department=self.nord
        )

    def enable_company(self):
        return self.client.post(
            reverse("entity-admin-enable", kwargs={"id": self.company.pk}),
            query_params={"entity_id": self.dreal.pk},
        )

    def test_enable_biomethane_producer_in_accessible_department(self):
        response = self.enable_company()

        self.assertEqual(response.status_code, 200)
        self.company.refresh_from_db()
        self.right_request.refresh_from_db()
        self.assertTrue(self.company.is_enabled)
        self.assertEqual(self.right_request.status, "ACCEPTED")
        self.assertTrue(UserRights.objects.filter(user=self.applicant, entity=self.company, role=UserRights.ADMIN).exists())

    def test_reject_producer_with_unit_outside_accessible_departments(self):
        self.unit.department = self.paris
        self.unit.save()
        response = self.enable_company()

        self.assertEqual(response.status_code, 400)
        self.company.refresh_from_db()
        self.right_request.refresh_from_db()
        self.assertFalse(self.company.is_enabled)
        self.assertEqual(self.right_request.status, "PENDING")

    def test_reject_other_entity_type_even_with_unit_in_accessible_department(self):
        self.company.entity_type = Entity.BIOMETHANE_PROVIDER
        self.company.save()
        response = self.enable_company()

        self.assertEqual(response.status_code, 400)
        self.company.refresh_from_db()
        self.right_request.refresh_from_db()
        self.assertFalse(self.company.is_enabled)
        self.assertEqual(self.right_request.status, "PENDING")

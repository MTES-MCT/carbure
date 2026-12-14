from django.contrib.contenttypes.models import ContentType
from django.test import TestCase
from django.urls import reverse
from rest_framework import status

from biomethane.factories.production_unit import BiomethaneProductionUnitFactory
from biomethane.models import BiomethaneDigestateStorage
from core.models import Department, Entity, ExternalAdminRights
from core.tests_utils import setup_current_user
from entity.models import EntityScope


class BiomethaneDigestateStorageViewsTests(TestCase):
    def setUp(self):
        self.producer_entity = Entity.objects.create(
            name="Test Producer",
            entity_type=Entity.BIOMETHANE_PRODUCER,
        )

        self.user = setup_current_user(
            self,
            "tester@carbure.local",
            "Tester",
            "gogogo",
            [(self.producer_entity, "RW")],
        )

        self.digestate_storage_url = reverse("biomethane-digestate-storage-list")
        self.base_params = {"entity_id": self.producer_entity.id}

    def test_list_digestate_storages(self):
        """Test listing all digestate storages for a producer."""
        # Create some storages
        BiomethaneDigestateStorage.objects.create(
            producer=self.producer_entity,
            type="LAGOON",
            capacity=5000.0,
            has_cover=True,
            has_biogas_recovery=True,
        )
        BiomethaneDigestateStorage.objects.create(
            producer=self.producer_entity,
            type="TANK",
            capacity=3000.0,
            has_cover=False,
            has_biogas_recovery=False,
        )

        response = self.client.get(self.digestate_storage_url, self.base_params)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 2)

    def test_create_digestate_storage(self):
        """Test creating a new digestate storage."""
        data = {
            "type": "LAGOON",
            "capacity": 4500.0,
            "has_cover": True,
            "has_biogas_recovery": False,
        }

        response = self.client.post(
            self.digestate_storage_url, data, content_type="application/json", query_params=self.base_params
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        # Verify it was created in database
        storage = BiomethaneDigestateStorage.objects.get(producer=self.producer_entity)
        self.assertEqual(storage.type, "LAGOON")
        self.assertEqual(storage.capacity, 4500.0)
        self.assertTrue(storage.has_cover)
        self.assertFalse(storage.has_biogas_recovery)

    def test_update_digestate_storage(self):
        """Test updating an existing digestate storage."""
        storage = BiomethaneDigestateStorage.objects.create(
            producer=self.producer_entity,
            type="LAGOON",
            capacity=5000.0,
            has_cover=False,
            has_biogas_recovery=False,
        )

        update_data = {
            "type": "LAGOON",
            "capacity": 6000.0,
            "has_cover": True,
            "has_biogas_recovery": True,
        }

        detail_url = reverse("biomethane-digestate-storage-detail", kwargs={"pk": storage.pk})
        response = self.client.put(detail_url, update_data, content_type="application/json", query_params=self.base_params)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Verify it was updated
        storage.refresh_from_db()
        self.assertEqual(storage.capacity, 6000.0)
        self.assertTrue(storage.has_cover)
        self.assertTrue(storage.has_biogas_recovery)

    def test_delete_digestate_storage(self):
        """Test deleting a digestate storage."""
        storage = BiomethaneDigestateStorage.objects.create(
            producer=self.producer_entity,
            type="TANK",
            capacity=3000.0,
            has_cover=False,
            has_biogas_recovery=False,
        )

        detail_url = reverse("biomethane-digestate-storage-detail", kwargs={"pk": storage.pk})
        response = self.client.delete(detail_url, query_params=self.base_params)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

        # Verify it was deleted
        self.assertEqual(BiomethaneDigestateStorage.objects.filter(producer=self.producer_entity).count(), 0)

    def test_list_only_shows_producer_storages(self):
        """Test that list endpoint only returns storages for the authenticated producer."""
        # Create storage for this producer
        BiomethaneDigestateStorage.objects.create(
            producer=self.producer_entity,
            type="LAGOON",
            capacity=5000.0,
            has_cover=True,
            has_biogas_recovery=True,
        )

        # Create storage for another producer
        other_producer = Entity.objects.create(
            name="Other Producer",
            entity_type=Entity.BIOMETHANE_PRODUCER,
        )
        BiomethaneDigestateStorage.objects.create(
            producer=other_producer,
            type="TANK",
            capacity=3000.0,
            has_cover=False,
            has_biogas_recovery=False,
        )

        response = self.client.get(self.digestate_storage_url, self.base_params)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # Should only see own storage
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["type"], "LAGOON")

    def test_list_digestate_storage_error_with_producer_using_producer_id_param(self):
        """Test that a producer cannot use producer_id param to access another producer's data (IDOR protection)."""
        producer_entity_2 = Entity.objects.create(
            name="Test Producer 2",
            entity_type=Entity.BIOMETHANE_PRODUCER,
        )

        params = {"entity_id": self.producer_entity.id, "producer_id": producer_entity_2.id}
        response = self.client.get(self.digestate_storage_url, params)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_list_empty_digestate_storage_forbidden_for_dreal(self):
        """A DREAL cannot bypass object permissions when the target has no storages."""
        dreal = Entity.objects.create(name="Test DREAL", entity_type=Entity.EXTERNAL_ADMIN)
        ExternalAdminRights.objects.create(entity=dreal, right=ExternalAdminRights.DREAL)
        setup_current_user(self, "dreal@carbure.local", "DREAL", "gogogo", [(dreal, "ADMIN")])

        response = self.client.get(
            self.digestate_storage_url, {"entity_id": dreal.id, "producer_id": self.producer_entity.id}
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_list_digestate_storage_with_dreal_and_producer_id(self):
        """Test DREAL can access digestate storage filtered by producer_id."""
        department = Department.objects.create(code_dept="13", name="Bouches-du-Rhône")
        BiomethaneProductionUnitFactory.create(producer=self.producer_entity, department=department)
        BiomethaneDigestateStorage.objects.create(
            producer=self.producer_entity, type="TANK", capacity=1000.0, has_cover=True, has_biogas_recovery=True
        )

        dreal = Entity.objects.create(name="Test DREAL", entity_type=Entity.EXTERNAL_ADMIN)
        ExternalAdminRights.objects.create(entity=dreal, right=ExternalAdminRights.DREAL)
        EntityScope.objects.create(
            entity=dreal,
            content_type=ContentType.objects.get_for_model(Department),
            object_id=department.id,
        )

        setup_current_user(self, "dreal@carbure.local", "DREAL", "gogogo", [(dreal, "ADMIN")])

        params = {"entity_id": dreal.id, "producer_id": self.producer_entity.id}
        response = self.client.get(self.digestate_storage_url, params)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["type"], "TANK")

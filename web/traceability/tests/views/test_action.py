from datetime import date, datetime, timezone
from decimal import Decimal
from unittest.mock import patch

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework import status

from core.models import Entity, ExternalAdminRights
from core.tests_utils import setup_current_user
from feedstocks.models import Classification
from traceability.factories import ActionFactory, MaterialFactory
from traceability.models import Action, ActionStatus, Industry
from traceability.services.parent_chain import annotate_parent_chain


class ActionViewsetQuerysetTest(TestCase):
    fixtures = ["json/countries.json"]

    def setUp(self):
        self.entity = Entity.objects.create(name="HRS", entity_type=Entity.HRS)
        self.other_entity = Entity.objects.create(name="Other HRS", entity_type=Entity.HRS)
        setup_current_user(self, "tester@carbure.local", "Tester", "password", [(self.entity, "RW")])

        self.list_url = reverse("traceability-action-list")
        self.base_params = {"entity_id": self.entity.id, "industry": Industry.H2}

        self.own_action = ActionFactory.create(holder=self.entity, industry=Industry.H2, quantity=Decimal("1000000.000"))
        self.other_holder_action = ActionFactory.create(holder=self.other_entity, industry=Industry.H2)
        self.child_of_own_action = ActionFactory.create(
            holder=self.other_entity,
            industry=Industry.H2,
            parent=self.own_action,
            quantity=Decimal("1.000"),
        )
        self.other_industry_action = ActionFactory.create(holder=self.entity, industry="BIOMASS")

    def test_industry_query_param_is_required(self):
        response = self.client.get(self.list_url, {"entity_id": self.entity.id})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_unknown_industry_query_param_is_rejected(self):
        response = self.client.get(
            self.list_url,
            {"entity_id": self.entity.id, "industry": "BIOMASS"},
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_list_sums_quantity_over_the_filtered_set(self):
        page = self.client.get(self.list_url, {**self.base_params, "page_size": 1})
        self.own_action.working_date = self.own_action.working_date.replace(year=2024)
        self.own_action.save(update_fields=["working_date"])
        self.child_of_own_action.working_date = self.child_of_own_action.working_date.replace(year=2020)
        self.child_of_own_action.save(update_fields=["working_date"])
        filtered = self.client.get(self.list_url, {**self.base_params, "year": 2024})
        empty = self.client.get(self.list_url, {**self.base_params, "year": 1999})

        self.assertEqual(page.status_code, status.HTTP_200_OK)
        self.assertEqual(len(page.data["results"]), 1)
        self.assertEqual(
            Decimal(page.data["total_quantity"]),
            self.own_action.quantity + self.child_of_own_action.quantity,
        )
        self.assertEqual(filtered.status_code, status.HTTP_200_OK)
        self.assertEqual(Decimal(filtered.data["total_quantity"]), self.own_action.quantity)
        self.assertEqual(empty.status_code, status.HTTP_200_OK)
        self.assertEqual(Decimal(empty.data["total_quantity"]), Decimal("0"))
        self.assertEqual(Decimal(empty.data["total_quantity_available"]), Decimal("0"))
        self.assertEqual(
            Decimal(page.data["total_quantity_available"]),
            self.own_action.quantity,
        )
        self.assertEqual(empty.data["results"], [])

    def test_list_orders_by_latest_status_then_id(self):
        same_time = datetime(2024, 1, 1, tzinfo=timezone.utc)
        ActionStatus.objects.filter(action=self.own_action).update(created_at=same_time)
        ActionStatus.objects.filter(action=self.child_of_own_action).update(created_at=same_time)
        touched = ActionFactory.create(holder=self.entity, industry=Industry.H2)
        ActionStatus.objects.create(action=self.own_action, status=ActionStatus.ACCEPTED)

        response = self.client.get(self.list_url, self.base_params)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [item["id"] for item in response.data["results"]],
            [self.own_action.id, touched.id, self.child_of_own_action.id],
        )

        ActionStatus.objects.filter(action__in=[self.own_action, touched, self.child_of_own_action]).update(
            created_at=same_time
        )
        tied = self.client.get(self.list_url, self.base_params)
        self.assertEqual(
            [item["id"] for item in tied.data["results"]],
            [touched.id, self.child_of_own_action.id, self.own_action.id],
        )

    def test_list_can_order_by_working_date_then_latest_status(self):
        self.own_action.working_date = date(2026, 3, 1)
        self.own_action.save(update_fields=["working_date"])
        self.child_of_own_action.working_date = date(2024, 1, 1)
        self.child_of_own_action.save(update_fields=["working_date"])
        same_month = ActionFactory.create(
            holder=self.entity,
            industry=Industry.H2,
            working_date=date(2024, 1, 1),
        )
        ActionStatus.objects.filter(action=self.child_of_own_action).update(
            created_at=datetime(2026, 2, 1, tzinfo=timezone.utc)
        )
        ActionStatus.objects.filter(action=same_month).update(created_at=datetime(2024, 6, 1, tzinfo=timezone.utc))

        response = self.client.get(
            self.list_url,
            {**self.base_params, "order_by": "-working_date,-latest_status"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [item["id"] for item in response.data["results"]],
            [self.own_action.id, self.child_of_own_action.id, same_month.id],
        )

    def test_list_includes_actions_held_or_whose_parent_is_held(self):
        response = self.client.get(self.list_url, self.base_params)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data["results"]]
        self.assertIn(self.own_action.id, ids)
        self.assertIn(self.child_of_own_action.id, ids)
        self.assertNotIn(self.other_holder_action.id, ids)

    def test_list_excludes_actions_from_another_industry(self):
        response = self.client.get(self.list_url, self.base_params)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data["results"]]
        self.assertIn(self.own_action.id, ids)
        self.assertNotIn(self.other_industry_action.id, ids)

    def test_list_includes_total_emissions(self):
        response = self.client.get(self.list_url, self.base_params)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        by_id = {item["id"]: item for item in response.data["results"]}
        self.assertIn("total_emissions", by_id[self.own_action.id])
        self.assertIn("total", by_id[self.own_action.id]["total_emissions"])
        self.assertEqual(by_id[self.own_action.id]["status"], "PENDING")

    def test_list_and_retrieve_expose_quantity_available(self):
        self.own_action.quantity = Decimal("100.000")
        self.own_action.save(update_fields=["quantity"])
        self.child_of_own_action.quantity = Decimal("40.000")
        self.child_of_own_action.save(update_fields=["quantity"])

        listing = self.client.get(self.list_url, self.base_params)
        detail = self.client.get(
            reverse("traceability-action-detail", args=[self.own_action.id]),
            self.base_params,
        )

        self.assertEqual(listing.status_code, status.HTTP_200_OK)
        by_id = {item["id"]: item for item in listing.data["results"]}
        self.assertEqual(by_id[self.own_action.id]["quantity_available"], "60.000")
        self.assertEqual(by_id[self.child_of_own_action.id]["quantity_available"], "40.000")
        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        self.assertEqual(detail.data["quantity_available"], "60.000")

    def test_list_keeps_exhausted_actions_unless_the_caller_filters_them(self):
        exhausted = ActionFactory.create(holder=self.entity, industry=Industry.H2, quantity=Decimal("30.000"))
        ActionFactory.create(
            holder=self.other_entity,
            industry=Industry.H2,
            parent=exhausted,
            quantity=Decimal("30.000"),
        )

        shown = self.client.get(self.list_url, self.base_params)
        available = self.client.get(self.list_url, {**self.base_params, "quantity_available": True})
        exhausted_only = self.client.get(self.list_url, {**self.base_params, "quantity_available": False})

        self.assertEqual(shown.status_code, status.HTTP_200_OK)
        self.assertIn(exhausted.id, [item["id"] for item in shown.data["results"]])
        self.assertIn(self.own_action.id, [item["id"] for item in shown.data["results"]])
        self.assertEqual(available.status_code, status.HTTP_200_OK)
        self.assertNotIn(exhausted.id, [item["id"] for item in available.data["results"]])
        self.assertIn(self.own_action.id, [item["id"] for item in available.data["results"]])
        self.assertEqual(exhausted_only.status_code, status.HTTP_200_OK)
        self.assertEqual([item["id"] for item in exhausted_only.data["results"]], [exhausted.id])

    def test_list_includes_inherited_material(self):
        child = ActionFactory.create(
            holder=self.other_entity,
            industry=Industry.H2,
            parent=self.own_action,
            material=None,
        )

        response = self.client.get(self.list_url, self.base_params)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        by_id = {item["id"]: item for item in response.data["results"]}
        self.assertIsNone(by_id[child.id]["material"])
        self.assertEqual(by_id[child.id]["inherited_fields"]["previous_material"]["id"], self.own_action.material_id)
        self.assertEqual(by_id[child.id]["inherited_fields"]["origin_material"]["id"], self.own_action.material_id)
        self.assertIsNone(by_id[self.own_action.id]["inherited_fields"]["previous_material"])
        self.assertEqual(
            by_id[self.own_action.id]["inherited_fields"]["origin_material"]["id"],
            self.own_action.material_id,
        )

    def test_retrieve_includes_inherited_material(self):
        child = ActionFactory.create(
            holder=self.other_entity,
            industry=Industry.H2,
            parent=self.own_action,
            material=None,
        )

        response = self.client.get(
            reverse("traceability-action-detail", args=[child.id]),
            self.base_params,
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsNone(response.data["material"])
        self.assertEqual(response.data["inherited_fields"]["previous_material"]["code"], self.own_action.material.code)
        self.assertEqual(response.data["inherited_fields"]["origin_material"]["name"], self.own_action.material.name)

    def test_retrieve_includes_total_emissions(self):
        response = self.client.get(
            reverse("traceability-action-detail", args=[self.own_action.id]),
            self.base_params,
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("total_emissions", response.data)
        self.assertIn("total", response.data["total_emissions"])

    def test_retrieve_annotates_only_the_requested_action(self):
        seen_pks = []

        def capture(queryset, **kwargs):
            seen_pks.extend(queryset.values_list("pk", flat=True))
            return annotate_parent_chain(queryset, **kwargs)

        with patch("traceability.services.parent_chain.annotate_parent_chain", side_effect=capture):
            response = self.client.get(
                reverse("traceability-action-detail", args=[self.own_action.id]),
                self.base_params,
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(seen_pks, [self.own_action.id])

    def test_list_annotates_the_page_once(self):
        seen = []

        def capture(queryset, **kwargs):
            seen.append(list(queryset.values_list("pk", flat=True)))
            return annotate_parent_chain(queryset, **kwargs)

        with patch("traceability.services.parent_chain.annotate_parent_chain", side_effect=capture):
            response = self.client.get(self.list_url, self.base_params)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(seen), 1)
        self.assertCountEqual(seen[0], [self.own_action.id, self.child_of_own_action.id])

    def test_empty_year_with_origin_material_stays_empty(self):
        response = self.client.get(
            self.list_url,
            {**self.base_params, "year": 1999, "origin_material": self.own_action.material.code},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["results"], [])

    def test_material_category_is_a_string_and_filters_by_category(self):
        first = Classification.objects.create(group="", category="Bois", subcategory="")
        second = Classification.objects.create(group="B", category="Bois", subcategory="Deux")
        third = Classification.objects.create(group="B", category="Paille", subcategory="Trois")
        self.own_action.material.classification = first
        self.own_action.material.save(update_fields=["classification"])
        other_material = MaterialFactory(classification=second)
        other = ActionFactory.create(holder=self.entity, industry=Industry.H2, material=other_material)
        ActionFactory.create(holder=self.entity, industry=Industry.H2, material=MaterialFactory(classification=third))
        matching = ActionFactory.create(holder=self.entity, industry=Industry.H2, material=self.own_action.material)
        unclassified = ActionFactory.create(holder=self.entity, industry=Industry.H2)

        response = self.client.get(self.list_url, {**self.base_params, "category": "Bois"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertCountEqual([row["id"] for row in response.data["results"]], [self.own_action.id, other.id, matching.id])
        self.assertTrue(all(row["material"]["category"] == "Bois" for row in response.data["results"]))

        options = self.client.get(reverse("traceability-action-filters"), {**self.base_params, "filter": "category"})
        self.assertEqual(options.status_code, status.HTTP_200_OK)
        self.assertEqual(options.data, ["Bois", "Paille"])

        response = self.client.get(self.list_url, {**self.base_params, "search": unclassified.pos_id})
        self.assertIsNone(response.data["results"][0]["material"]["category"])

    def test_list_filters_by_origin_material(self):
        other = MaterialFactory(code="CH4", name="Méthane")
        child = ActionFactory.create(
            holder=self.other_entity,
            industry=Industry.H2,
            parent=self.own_action,
            material=other,
        )

        response = self.client.get(
            self.list_url,
            {**self.base_params, "origin_material": self.own_action.material.code},
        )
        excluded = self.client.get(self.list_url, {**self.base_params, "origin_material": other.code})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data["results"]]
        self.assertCountEqual(ids, [self.own_action.id, self.child_of_own_action.id, child.id])
        self.assertEqual(excluded.status_code, status.HTTP_200_OK)
        self.assertEqual(excluded.data["results"], [])

    def test_retired_origin_material_remains_available_in_history_and_filters(self):
        material = self.own_action.material
        material.is_active = False
        material.save(update_fields=["is_active"])

        response = self.client.get(self.list_url, {**self.base_params, "origin_material": material.code})
        filters = self.client.get(
            reverse("traceability-action-filters"),
            {**self.base_params, "filter": "origin_material"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        by_id = {item["id"]: item for item in response.data["results"]}
        self.assertIn(self.own_action.pk, by_id)
        self.assertEqual(by_id[self.own_action.pk]["inherited_fields"]["origin_material"]["id"], material.pk)
        self.assertEqual(filters.status_code, status.HTTP_200_OK)
        self.assertIn(material.code, filters.data)

    def test_origin_material_filter_walks_once_then_annotates_the_page(self):
        with CaptureQueriesContext(connection) as captured:
            response = self.client.get(
                self.list_url,
                {**self.base_params, "origin_material": self.own_action.material.code},
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        recursive = [query["sql"] for query in captured.captured_queries if "with recursive" in query["sql"].lower()]
        self.assertEqual(len(recursive), 2)
        self.assertNotIn("ei_sum", recursive[0].lower())
        self.assertNotIn("action_status", recursive[0].lower())
        self.assertIn("ei_sum", recursive[1].lower())

    def test_filters_lists_origin_material_codes(self):
        other = MaterialFactory(code="CH4", name="Méthane")
        ActionFactory.create(
            holder=self.other_entity,
            industry=Industry.H2,
            parent=self.own_action,
            material=other,
        )

        response = self.client.get(
            reverse("traceability-action-filters"),
            {**self.base_params, "filter": "origin_material"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, [self.own_action.material.code])


class ActionViewsetAdminQuerysetTest(TestCase):
    fixtures = ["json/countries.json"]

    def setUp(self):
        self.hrs = Entity.objects.create(name="HRS", entity_type=Entity.HRS)
        self.other_hrs = Entity.objects.create(name="Other HRS", entity_type=Entity.HRS)
        self.h2_admin = Entity.objects.create(name="H2 Admin", entity_type=Entity.EXTERNAL_ADMIN)
        ExternalAdminRights.objects.create(entity=self.h2_admin, right=ExternalAdminRights.H2)
        self.elec_admin = Entity.objects.create(name="ELEC Admin", entity_type=Entity.EXTERNAL_ADMIN)
        ExternalAdminRights.objects.create(entity=self.elec_admin, right=ExternalAdminRights.ELEC)

        setup_current_user(self, "admin@carbure.local", "Admin", "password", [(self.h2_admin, "RW")])

        self.list_url = reverse("traceability-action-list")
        self.import_url = reverse("traceability-action-import-actions")
        self.admin_params = {"entity_id": self.h2_admin.id, "industry": Industry.H2}

        self.hrs_action = ActionFactory.create(holder=self.hrs, industry=Industry.H2)
        self.other_hrs_action = ActionFactory.create(holder=self.other_hrs, industry=Industry.H2)
        self.other_industry_action = ActionFactory.create(holder=self.hrs, industry="BIOMASS")

    def test_admin_lists_every_action_of_the_industry(self):
        response = self.client.get(self.list_url, self.admin_params)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data["results"]]
        self.assertCountEqual(ids, [self.hrs_action.id, self.other_hrs_action.id])

    def test_admin_retrieves_an_action_held_by_another_entity(self):
        response = self.client.get(
            reverse("traceability-action-detail", args=[self.other_hrs_action.id]),
            self.admin_params,
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["id"], self.other_hrs_action.id)

    def test_admin_cannot_destroy_or_import(self):
        destroy_response = self.client.delete(
            reverse("traceability-action-detail", args=[self.hrs_action.id]),
            query_params=self.admin_params,
        )
        import_response = self.client.post(self.import_url, query_params=self.admin_params)

        self.assertEqual(destroy_response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(import_response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(Action.objects.filter(pk=self.hrs_action.id).exists())

    def test_other_industry_admin_is_forbidden(self):
        setup_current_user(self, "elec@carbure.local", "Elec", "password", [(self.elec_admin, "RW")])

        response = self.client.get(
            self.list_url,
            {"entity_id": self.elec_admin.id, "industry": Industry.H2},
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

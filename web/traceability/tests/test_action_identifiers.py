from datetime import date, datetime, timezone
from decimal import Decimal
from importlib import import_module
from unittest.mock import patch

from django.apps import apps
from django.db import IntegrityError, connection, transaction
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from traceability.factories import ActionFactory
from traceability.models import Action, ActionStatus
from traceability.models.action import Industry
from traceability.serializers.action import ActionParentSerializer


def carbure_prefix(action):
    return f"C{action.created_at.year}-{action.industry}-"


class ActionIdentifierTest(TestCase):
    fixtures = ["json/countries.json"]

    def test_carbure_id_is_stored_with_a_random_alphanumeric_code(self):
        action = ActionFactory.create(industry=Industry.H2)
        stored = Action.unannotated.get(pk=action.pk)

        self.assertEqual(action.carbure_id, stored.carbure_id)
        self.assertRegex(stored.carbure_id, rf"^C{stored.created_at.year}-H2-[a-zA-Z0-9]{{12}}$")

    def test_carbure_id_survives_updates_without_regeneration(self):
        action = ActionFactory.create(industry=Industry.H2)
        carbure_id = action.carbure_id
        action.industry = Industry.SOLID_BIOMASS
        with patch("traceability.models.action.secrets.choice") as choice:
            action.save(update_fields=["industry"])
        choice.assert_not_called()
        self.assertEqual(Action.unannotated.get(pk=action.pk).carbure_id, carbure_id)

    def test_migration_uses_each_actions_creation_year_and_industry(self):
        first = ActionFactory.create(industry=Industry.H2)
        second = ActionFactory.create(industry=Industry.SOLID_BIOMASS)
        Action.unannotated.filter(pk=first.pk).update(created_at=datetime(2023, 12, 31, 23, 30, tzinfo=timezone.utc))
        Action.unannotated.filter(pk=second.pk).update(created_at=datetime(2024, 1, 1, tzinfo=timezone.utc))
        Action.unannotated.filter(pk__in=[first.pk, second.pk]).update(carbure_id="")
        migration = import_module("traceability.migrations.0031_action_carbure_id")

        with connection.schema_editor(atomic=False) as schema_editor:
            migration.fill_carbure_ids(apps, schema_editor)

        self.assertRegex(Action.unannotated.get(pk=first.pk).carbure_id, r"^C2023-H2-[a-zA-Z0-9]{12}$")
        self.assertRegex(Action.unannotated.get(pk=second.pk).carbure_id, r"^C2024-SB-[a-zA-Z0-9]{12}$")

    def test_created_at_is_set_on_save_and_kept(self):
        action = ActionFactory.create(pos_id="POS-1")
        fetched = Action.objects.get(pk=action.pk)

        self.assertIsNotNone(fetched.created_at)
        self.assertTrue(fetched.carbure_id.startswith(carbure_prefix(fetched)))
        self.assertEqual(fetched.pos_id, "POS-1")

        created_at = fetched.created_at
        carbure_id = fetched.carbure_id
        fetched.save()
        fetched = Action.objects.get(pk=action.pk)
        self.assertEqual(fetched.created_at, created_at)
        self.assertEqual(fetched.carbure_id, carbure_id)
        self.assertTrue(fetched.carbure_id.startswith(carbure_prefix(fetched)))

    def test_blank_pos_id_is_stored_as_null(self):
        action = ActionFactory.create(pos_id="POS-BLANK")
        action.pos_id = ""
        action.save()
        action = Action.objects.get(pk=action.pk)

        self.assertIsNone(action.pos_id)
        self.assertTrue(action.carbure_id.startswith(carbure_prefix(action)))

    def test_several_actions_can_omit_pos_id(self):
        first = ActionFactory.create(pos_id=None)
        second = ActionFactory.create(pos_id="")
        first = Action.objects.get(pk=first.pk)
        second = Action.objects.get(pk=second.pk)

        self.assertIsNone(first.pos_id)
        self.assertIsNone(second.pos_id)
        self.assertTrue(first.carbure_id.startswith(carbure_prefix(first)))
        self.assertTrue(second.carbure_id.startswith(carbure_prefix(second)))
        self.assertNotEqual(first.carbure_id, second.carbure_id)

    def test_parent_serializer_omits_carbure_id(self):
        parent = ActionFactory.create(pos_id="POS-PARENT")
        child = Action.objects.get(pk=ActionFactory.create(pos_id="POS-CHILD", parent=parent).pk)

        self.assertTrue(child.carbure_id.startswith(carbure_prefix(child)))
        parent_data = ActionParentSerializer(child.parent).data
        self.assertNotIn("carbure_id", parent_data)
        self.assertEqual(parent_data["holder"]["name"], parent.holder.name)

    def test_pos_id_stays_unique_when_set(self):
        ActionFactory.create(pos_id="POS-UNIQUE")
        duplicate = ActionFactory.create(pos_id="POS-OTHER")
        duplicate.pos_id = "POS-UNIQUE"

        with self.assertRaises(IntegrityError), transaction.atomic():
            duplicate.save()

    def test_bulk_create_assigns_carbure_id_without_pos_id(self):
        holder = ActionFactory.create(pos_id="POS-HOLDER").holder
        with patch.object(Action, "save", side_effect=AssertionError("Actions must be inserted in bulk")):
            with CaptureQueriesContext(connection) as queries:
                created = list(
                    Action.bulk_create(
                        [
                            Action(
                                pos_id="",
                                holder=holder,
                                industry=Industry.H2,
                                type=Action.CONSUME,
                                working_date=date(2026, 1, 1),
                                quantity=Decimal("1.000"),
                            ),
                            Action(
                                pos_id=None,
                                holder=holder,
                                industry=Industry.H2,
                                type=Action.CONSUME,
                                working_date=date(2026, 1, 1),
                                quantity=Decimal("2.000"),
                            ),
                        ]
                    )
                )

        action_table = connection.ops.quote_name(Action._meta.db_table)
        inserts = [query for query in queries if query["sql"].startswith(f"INSERT INTO {action_table} ")]
        self.assertEqual(len(inserts), 1)
        self.assertEqual(len(created), 2)
        self.assertEqual(ActionStatus.objects.filter(action__in=created, status=ActionStatus.CREATED).count(), 2)
        self.assertEqual({action.pos_id for action in created}, {None})
        self.assertTrue(all(action.carbure_id.startswith(carbure_prefix(action)) for action in created))
        self.assertNotEqual(created[0].carbure_id, created[1].carbure_id)

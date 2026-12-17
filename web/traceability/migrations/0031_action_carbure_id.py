import secrets
import string
from datetime import timezone

from django.db import migrations, models


def fill_carbure_ids(apps, schema_editor):
    Action = apps.get_model("traceability", "Action")
    actions = Action.objects.using(schema_editor.connection.alias)
    alphabet = string.ascii_letters + string.digits
    existing_actions = list(actions.all())
    for action in existing_actions:
        year = action.created_at.astimezone(timezone.utc).year
        code = "".join(secrets.choice(alphabet) for _ in range(12))
        action.carbure_id = f"C{year}-{action.industry}-{code}"
    actions.bulk_update(existing_actions, ["carbure_id"])


class Migration(migrations.Migration):
    dependencies = [
        ("traceability", "0030_action_ordering_latest_status"),
    ]

    operations = [
        migrations.AddField(
            model_name="action",
            name="carbure_id",
            field=models.CharField(
                db_index=True, editable=False, max_length=35, null=True, verbose_name="Identifiant Carbure"
            ),
        ),
        migrations.RunPython(fill_carbure_ids, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="action",
            name="carbure_id",
            field=models.CharField(db_index=True, editable=False, max_length=35, verbose_name="Identifiant Carbure"),
        ),
    ]

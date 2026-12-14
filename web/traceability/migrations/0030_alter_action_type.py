from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("traceability", "0029_action_ordering_working_date"),
    ]

    operations = [
        migrations.AlterField(
            model_name="action",
            name="type",
            field=models.CharField(
                choices=[
                    ("CONSUME", "CONSUME"),
                    ("VALORIZE", "VALORIZE"),
                    ("TRANSFER", "TRANSFER"),
                    ("RETIRE", "RETIRE"),
                ],
                max_length=16,
                verbose_name="Type d'action",
            ),
        ),
    ]

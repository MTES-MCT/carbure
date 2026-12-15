from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("traceability", "0029_action_ordering_working_date"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="action",
            options={
                "ordering": [],
                "verbose_name": "Action",
                "verbose_name_plural": "Actions",
            },
        ),
    ]

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("traceability", "0028_redmaterial_material_red_material_materialghgdefault"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="action",
            options={
                "ordering": ["-working_date", "id"],
                "verbose_name": "Action",
                "verbose_name_plural": "Actions",
            },
        ),
    ]

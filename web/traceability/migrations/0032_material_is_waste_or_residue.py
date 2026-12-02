from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("traceability", "0031_material_ademe"),
    ]

    operations = [
        migrations.AddField(
            model_name="material",
            name="is_waste_or_residue",
            field=models.BooleanField(default=False, verbose_name="Déchet ou résidu"),
        ),
    ]

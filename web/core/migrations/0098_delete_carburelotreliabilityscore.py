from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0097_merge_20261125_1111"),
    ]

    operations = [
        migrations.DeleteModel(name="CarbureLotReliabilityScore"),
    ]

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("traceability", "0031_action_carbure_id"),
    ]

    operations = [
        migrations.RenameField(
            model_name="action",
            old_name="shipping_distance",
            new_name="shipping_distance_max",
        ),
        migrations.AlterField(
            model_name="action",
            name="shipping_distance_max",
            field=models.PositiveIntegerField(blank=True, null=True, verbose_name="Distance de livraison maximale"),
        ),
        migrations.AddField(
            model_name="action",
            name="shipping_distance_min",
            field=models.PositiveIntegerField(blank=True, null=True, verbose_name="Distance de livraison minimale"),
        ),
        migrations.AddConstraint(
            model_name="action",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(shipping_distance_min__isnull=True)
                    | models.Q(shipping_distance_max__isnull=True)
                    | models.Q(shipping_distance_min__lte=models.F("shipping_distance_max"))
                ),
                name="action_shipping_distance_min_lte_max",
            ),
        ),
    ]

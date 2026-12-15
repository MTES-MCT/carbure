from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0104_alter_genericcertificate_certificate_type"),
    ]

    operations = [
        # These columns are compared by a subquery when listing eligible users.
        # Convert existing columns as well as each table's default collation.
        migrations.RunSQL(
            sql=[
                "ALTER TABLE ext_admin_rights CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;",
                "ALTER TABLE core_entityautojoinpermission CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;",
            ],
            # Previous collations vary by database; keep the compatible collation on rollback.
            reverse_sql=migrations.RunSQL.noop,
        ),
    ]

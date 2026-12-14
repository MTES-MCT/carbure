from django.db import migrations


def delete_obsolete_errors(apps, schema_editor):
    GenericError = apps.get_model("core", "GenericError")
    GenericError.objects.using(schema_editor.connection.alias).filter(
        error__in=["EEC_ANORMAL_HIGH", "EP_ANORMAL_HIGH", "ETD_ANORMAL_HIGH"],
    ).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0100_remove_obsolete_ghg_reduction_errors"),
    ]

    operations = [
        migrations.RunPython(delete_obsolete_errors, migrations.RunPython.noop),
    ]

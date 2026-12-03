from django.db import migrations


def grant_existing_crm(apps, schema_editor):
    agency = apps.get_model("agencies", "Agency")
    entitlement = apps.get_model("platform_core", "ModuleEntitlement")
    database = schema_editor.connection.alias
    entitlement.objects.using(database).bulk_create(
        (
            entitlement(agency_id=agency_id, module="crm", allocated=True, enabled=True)
            for agency_id in agency.objects.using(database).values_list("id", flat=True).iterator()
        ),
        ignore_conflicts=True,
    )


class Migration(migrations.Migration):
    dependencies = [("platform_core", "0001_initial")]
    operations = [migrations.RunPython(grant_existing_crm, migrations.RunPython.noop)]

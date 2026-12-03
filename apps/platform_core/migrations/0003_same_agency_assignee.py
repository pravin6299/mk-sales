from django.db import migrations


def add_constraint(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute(
            "ALTER TABLE agencies_membership ADD CONSTRAINT membership_agency_id_unique "
            "UNIQUE (agency_id, id)"
        )
        schema_editor.execute(
            "ALTER TABLE crm_lead ADD CONSTRAINT lead_assignee_same_agency "
            "FOREIGN KEY (agency_id, assignee_id) REFERENCES agencies_membership (agency_id, id) "
            "DEFERRABLE INITIALLY DEFERRED"
        )


def remove_constraint(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute("ALTER TABLE crm_lead DROP CONSTRAINT lead_assignee_same_agency")
        schema_editor.execute("ALTER TABLE agencies_membership DROP CONSTRAINT membership_agency_id_unique")


class Migration(migrations.Migration):
    dependencies = [("platform_core", "0002_preserve_crm_access"), ("crm", "0001_initial")]
    operations = [migrations.RunPython(add_constraint, remove_constraint)]

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.agencies.models import Agency
from apps.platform_core.models import AuditEntry, ModuleEntitlement
from apps.platform_core.services import MODULE_DEPENDENCIES, available_modules

SUPPORTED = ("crm", "delivery", "finance", "procurement", "automation", "visual_automation",
             "costing", "campaigns", "portal", "inbox")


class Command(BaseCommand):
    help = "Enable specified agency operations modules for a local demo workspace."

    def add_arguments(self, parser):
        parser.add_argument("workspace_name")
        parser.add_argument("modules", nargs="+", choices=SUPPORTED)

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Sandbox setup requires DJANGO_DEBUG=1.")
        matches = list(Agency.objects.select_for_update().filter(name=options["workspace_name"])[:2])
        if len(matches) != 1:
            raise CommandError("Specify a unique local workspace name.")
        agency = matches[0]
        requested = set(options["modules"])
        for key in reversed(MODULE_DEPENDENCIES):
            if key in requested:
                requested.update(MODULE_DEPENDENCIES[key])
        for module in sorted(requested):
            grant, created = ModuleEntitlement.objects.get_or_create(
                agency=agency, module=module, defaults={"allocated": True, "enabled": True},
            )
            if not created and not (grant.allocated and grant.enabled):
                grant.allocated = grant.enabled = True
                grant.revision += 1
                grant.save(update_fields=["allocated", "enabled", "revision"])
            elif not created:
                continue
            AuditEntry.objects.create(agency=agency, action="sandbox.module.enabled", subject_id=module)
        self.stdout.write(", ".join(sorted(available_modules(agency.pk))))

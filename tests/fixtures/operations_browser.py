from io import StringIO

from django.core.management import call_command

from apps.agencies.models import Agency
from apps.platform_core.models import ModuleEntitlement
from apps.portal.tests import project_fixture

stdout = StringIO()
call_command("provision_pilot", "Operations Browser Studio", "browser-owner@example.test", stdout=stdout)
agency = Agency.objects.get(name="Operations Browser Studio")
project_fixture(agency, "Operations browser project")
for module in ("campaigns", "procurement", "costing", "inbox", "visual_automation"):
    ModuleEntitlement.objects.create(agency=agency, module=module, allocated=True, enabled=True)
print(stdout.getvalue().strip())

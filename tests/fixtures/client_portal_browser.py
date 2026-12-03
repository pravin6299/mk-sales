from django.contrib.auth import get_user_model

from apps.agencies.models import Agency, Membership
from apps.journey.models import Deliverable
from apps.platform_core.models import ModuleEntitlement
from apps.portal.models import ProjectShare
from apps.portal.services import invite_client, share_review
from apps.portal.tests import project_fixture

agency = Agency.objects.create(name="Portal Browser Studio")
owner = Membership.objects.create(agency=agency, role="owner", user=get_user_model().objects.create_user("portal-fixture-owner"))
for module in ("crm", "delivery", "portal"):
    ModuleEntitlement.objects.create(agency=agency, module=module, enabled=True, allocated=True)
project = project_fixture(agency, "Client campaign project")
ProjectShare.objects.create(project=project, published=True, show_quote=True)
deliverable = Deliverable.objects.create(project=project, description="Brand concept", version=1)
share_review(owner, project.pk, deliverable.pk, None)
print(invite_client(owner, project.pk, "browser-client@example.test"))

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from apps.agencies.models import Agency, Membership
from apps.campaigns.models import Campaign
from apps.portal.tests import project_fixture
from apps.procurement.models import Vendor

from .models import ModuleEntitlement


class ProfileTests(TestCase):
    def test_six_profiles_and_direct_id_isolation(self):
        workspace = Agency.objects.create(name="Profile workspace")
        owner = Membership.objects.create(agency=workspace, role="owner", user=get_user_model().objects.create_user("profile-owner"))
        staff = Membership.objects.create(agency=workspace, role="team", user=get_user_model().objects.create_user("profile-staff"))
        for key in ("crm", "delivery", "campaigns", "finance", "procurement"):
            ModuleEntitlement.objects.create(agency=workspace, module=key, enabled=True, allocated=True)
        project = project_fixture(workspace)
        other_project = project_fixture(Agency.objects.create(name="Other workspace"), "Hidden project")
        campaign = Campaign.objects.create(project=project, title="Profile campaign", kind="Search", objective="Demo",
                                           budget=100, currency="INR", manager=owner,
                                           starts_on=timezone.localdate(), ends_on=timezone.localdate())
        vendor = Vendor.objects.create(agency=workspace, company="Profile vendor")
        root = f"/api/v1/workspaces/{workspace.pk}/profiles/"
        self.client.force_login(owner.user)
        for kind, pk in (("lead", project.deal.lead_id), ("project", project.pk), ("client", project.client_id),
                         ("employee", staff.pk), ("campaign", campaign.pk), ("vendor", vendor.pk)):
            with self.subTest(kind=kind):
                response = self.client.get(f"{root}{kind}/{pk}/")
                self.assertEqual(response.status_code, 200, response.content)
        result = self.client.get(f"{root}client/{project.client_id}/").json()
        self.assertIn("Projects", [section["title"] for section in result["sections"]])
        self.assertEqual(self.client.get(f"{root}project/{other_project.pk}/").status_code, 404)
        self.assertEqual(self.client.get(f"{root}employee/nope/").status_code, 400)
        self.client.force_login(staff.user)
        self.assertEqual(self.client.get(f"{root}employee/{owner.pk}/").status_code, 404)
        self.assertEqual(self.client.get(f"{root}client/{project.client_id}/").status_code, 404)

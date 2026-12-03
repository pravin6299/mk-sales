from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from apps.agencies.models import Agency, Membership
from apps.campaigns.models import Campaign
from apps.journey.models import Task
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
        Task.objects.bulk_create([Task(project=project, assignee=staff, title=f"Task {index}") for index in range(25)])
        url = f"{root}project/{project.pk}/"
        first = self.client.get(url, {"section": "Open tasks"}).json()["sections"][0]
        second = self.client.get(url, {"section": "Open tasks", "page": 2}).json()["sections"][0]
        self.assertEqual(len(first["rows"]), 20)
        self.assertTrue(first["more"])
        self.assertEqual(len(second["rows"]), 5)
        self.assertFalse(second["more"])
        self.assertFalse({row["id"] for row in first["rows"]} & {row["id"] for row in second["rows"]})
        self.assertEqual(self.client.get(url, {"page": -1}).status_code, 400)
        self.client.force_login(staff.user)
        self.assertEqual(self.client.get(f"{root}employee/{owner.pk}/").status_code, 404)
        self.assertEqual(self.client.get(f"{root}client/{project.client_id}/").status_code, 404)

    def test_directory_filters_and_respects_workspace_and_role(self):
        from apps.crm.models import Lead
        from apps.journey.models import Quotation

        workspace = Agency.objects.create(name="Directory lab")
        foreign = Agency.objects.create(name="Foreign directory")
        for module in ("crm", "delivery"):
            ModuleEntitlement.objects.create(agency=workspace, module=module, enabled=True, allocated=True)
        user_model = get_user_model()
        owner = user_model.objects.create_user("directory-owner")
        outsider = user_model.objects.create_user("directory-outsider")
        Membership.objects.create(agency=workspace, user=owner, role="owner")
        Membership.objects.create(agency=foreign, user=outsider, role="owner")
        project = project_fixture(workspace, "Directory sample")
        project_fixture(foreign, "Hidden directory sample")
        Lead.objects.bulk_create([Lead(agency=workspace, name=f"Inquiry {i:02}", phone=str(i), normalized_phone=str(i))
                                  for i in range(25)])
        accepted = project.client.quotation
        Quotation.objects.create(deal=project.deal, description="Later version", number=2,
                                 amount=200, currency="INR", expires_on=timezone.localdate())
        root = f"/api/v1/workspaces/{workspace.pk}/directory/"
        self.client.force_login(owner)
        one = self.client.get(root + "leads/", {"q": "Inquiry"}).json()
        two = self.client.get(root + "leads/", {"q": "Inquiry", "page": 2}).json()
        self.assertEqual((len(one["records"]), len(two["records"])), (20, 5))
        self.assertTrue(one["more"])
        self.assertFalse(two["more"])
        deal = self.client.get(root + "journey/", {"status": "project"}).json()["records"]
        self.assertEqual([row["id"] for row in deal], [str(project.deal_id)])
        quotes = self.client.get(root + "quotations/").json()["records"]
        self.assertEqual({row["id"]: row["status"] for row in quotes}[str(accepted.pk)], "Accepted")
        self.assertEqual(self.client.get(root + "projects/", {"q": "Hidden"}).json()["records"], [])
        self.client.force_login(outsider)
        self.assertEqual(self.client.get(root + "leads/").status_code, 404)

    def test_editors_scope_lead_assignment_and_preserve_commercial_history(self):
        from apps.platform_core.models import AuditEntry

        workspace = Agency.objects.create(name="Editor workspace")
        other = Agency.objects.create(name="Outside editor workspace")
        users = get_user_model()
        owner = Membership.objects.create(agency=workspace, role="owner", user=users.objects.create_user("editor-owner"))
        seller = Membership.objects.create(agency=workspace, role="sales", user=users.objects.create_user("editor-sales"))
        stranger = Membership.objects.create(agency=other, role="sales", user=users.objects.create_user("editor-outsider"))
        for key in ("crm", "delivery"):
            ModuleEntitlement.objects.create(agency=workspace, module=key, enabled=True, allocated=True)
        project = project_fixture(workspace)
        lead = project.deal.lead
        self.client.force_login(owner.user)
        root = f"/api/v1/workspaces/{workspace.pk}/"
        url = f"{root}lead-editor/{lead.pk}/"
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        payload = {**response.json()["values"], "notes": "Review packaging", "assignee": stranger.pk}
        self.assertEqual(self.client.put(url, payload, content_type="application/json").status_code, 400)
        payload["assignee"] = seller.pk
        self.assertEqual(self.client.put(url, payload, content_type="application/json").status_code, 200)
        lead.refresh_from_db()
        self.assertEqual((lead.assignee_id, lead.notes), (seller.pk, "Review packaging"))
        self.assertTrue(AuditEntry.objects.filter(subject_id=str(lead.pk), action="lead.details.updated").exists())
        self.assertEqual(self.client.post(f"{url}archive/").status_code, 409)
        client_url = f"{root}client-editor/{project.client_id}/"
        record = {"company": "Revised customer contact", "contact_email": "accounts@example.test"}
        self.assertEqual(self.client.put(client_url, record, content_type="application/json").status_code, 200)
        self.assertEqual(self.client.get(client_url).json(), record)
        self.client.force_login(stranger.user)
        self.assertEqual(self.client.get(client_url).status_code, 404)

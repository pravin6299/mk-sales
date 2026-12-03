from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.agencies.models import Agency, Membership
from apps.documents.models import LeadAttachment
from apps.platform_core.models import ModuleEntitlement, OutboxEvent
from apps.portal.tests import project_fixture

from .models import ContentItem


class CampaignTests(TestCase):
    def test_calendar_creative_revision_and_isolation(self):
        agency = Agency.objects.create(name="Campaign pilot")
        owner = get_user_model().objects.create_user("campaign-owner")
        member = Membership.objects.create(user=owner, agency=agency, role="owner")
        for module in ("crm", "delivery", "campaigns"):
            ModuleEntitlement.objects.create(agency=agency, module=module, enabled=True, allocated=True)
        project = project_fixture(agency)
        client = APIClient()
        client.force_login(owner)
        root = f"/api/v1/workspaces/{agency.pk}/campaigns/"
        now = timezone.now()
        day = timezone.localdate(now)
        def post(path, **body):
            answer = client.post(path, body, format="json")
            self.assertIn(answer.status_code, [200, 201], answer.content)
            return answer.json()["id"]

        campaign = post(root, project_id=project.pk, manager_id=member.pk, title="Campaign A",
                        kind="Local events", objective="Reach new customers", budget="1000.00",
                        starts_on=day, ends_on=day + timedelta(days=3))
        path = f"{root}{campaign}/"
        item = post(path + "content/", title="Promotional image", channel="Print",
                    deadline=now + timedelta(days=1), assignee_id=member.pk)
        asset = post(path + "asset/", title="Campaign key visual", tags=["Print"])
        file = LeadAttachment.objects.create(lead=project.deal.lead, filename="preview.png", content_type="image/png",
                                             storage_key="fixture-image", size=12)
        self.assertEqual(client.post(path + "version/", {"asset_id": asset, "file_id": file.pk}).status_code, 404)
        file.scan_state = "clean"
        file.save(update_fields=["scan_state"])
        version = post(path + "version/", asset_id=asset, file_id=file.pk, revision_note="Initial version")
        post(path + "advance/", item_id=item, action="review", version_id=version)
        self.assertEqual(client.post(path + "advance/", {"item_id": item, "action": "publish"}).status_code, 409)
        post(path + "advance/", item_id=item, action="approve")
        post(path + "advance/", item_id=item, action="publish")
        self.assertEqual(ContentItem.objects.get(pk=item).status, "published")
        data = client.get(path, {"tag": "print", "from": str(day)}).json()
        self.assertEqual(len(data["assets"][0]["versions"]), 1)
        self.assertEqual(data["content"][0]["title"], "Promotional image")
        self.assertEqual(OutboxEvent.objects.filter(agency=agency, type="content.published").count(), 1)
        outside = get_user_model().objects.create_user("campaign-other")
        Membership.objects.create(user=outside, agency=Agency.objects.create(name="Other agency"), role="owner")
        client.force_login(outside)
        self.assertEqual(client.get(path).status_code, 404)

from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.agencies.models import Agency, Membership
from apps.platform_core.models import ModuleEntitlement


@override_settings(SANDBOX_COMMUNICATIONS_ENABLED=True)
class InboxTests(TestCase):
    def test_mock_delivery_unread_notes_and_tenant_scope(self):
        self.enterContext(self.settings(CONNECTOR_ENCRYPTION_KEY=Fernet.generate_key().decode()))
        agency = Agency.objects.create(name="Inbox pilot")
        owner = get_user_model().objects.create_user("inbox-owner")
        Membership.objects.create(agency=agency, user=owner, role="owner")
        for module in ("crm", "inbox"):
            ModuleEntitlement.objects.create(agency=agency, module=module, enabled=True, allocated=True)
        client = APIClient()
        client.force_login(owner)
        root = f"/api/v1/workspaces/{agency.pk}/inbox/"
        thread = client.post(root + "start/", {"title": "Mock inquiry", "channel": "email", "text": "Greeting"}).json()["id"]
        self.assertTrue(client.get(root, {"unread": 1}).json()["threads"])
        for name, data in (
            ("note", {"text": "PRIVATE STAFF NOTE"}),
            ("reply", {"text": "Fixture reply", "consent": True}),
            ("read", {}),
        ):
            result = client.post(root + name + "/", {"thread_id": thread, **data}, format="json")
            self.assertEqual(result.status_code, 200, result.content)
        self.assertFalse(client.get(root, {"unread": 1}).json()["threads"])
        message = client.get(root, {"thread": thread}).json()["thread"]["messages"][0]
        self.assertEqual(message["delivery"], "delivered")
        other = get_user_model().objects.create_user("inbox-peer")
        Membership.objects.create(agency=agency, user=other, role="client")
        client.force_login(other)
        self.assertEqual(client.get(root, {"thread": thread}).status_code, 403)

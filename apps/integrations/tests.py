import hashlib
import hmac
import json
from time import time

import httpx
from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase

from apps.agencies.models import Agency, Membership
from apps.crm.models import Lead
from apps.platform_core.models import ModuleEntitlement, OutboxEvent

from .connectors import SandboxConnector, TemporaryProviderFailure, seal
from .models import Connection, Receipt


class ConnectorFixture(TestCase):
    def setUp(self):
        self.enterContext(self.settings(CONNECTOR_ENCRYPTION_KEY=Fernet.generate_key().decode()))
        agency = Agency.objects.create(name="Website Studio")
        member = Membership.objects.create(
            agency=agency, user=get_user_model().objects.create_user(username="website-owner"), role="owner",
        )
        ModuleEntitlement.objects.create(agency=agency, module="crm", allocated=True, enabled=True)
        self.conn = Connection(agency=agency, service_member=member, provider=Connection.Provider.WEBSITE)
        self.secret = "local-test-inquiry-secret"
        self.conn.sealed_credentials = seal(self.conn, {"webhook_secret": self.secret})
        self.conn.save()
        self.route = f"/api/v1/integrations/website/{self.conn.pk}/"

    def send(self, event, phone, *, secret=None, timestamp=None):
        timestamp = str(int(time()) if timestamp is None else timestamp)
        body = json.dumps({"name": "Website visitor", "phone": phone})
        signature = hmac.new(
            (secret or self.secret).encode(), f"{timestamp}.{event}.{body}".encode(), hashlib.sha256,
        ).hexdigest()
        return self.client.post(
            self.route, body, content_type="application/json",
            HTTP_X_WEBHOOK_TIMESTAMP=timestamp, HTTP_X_WEBHOOK_EVENT=event,
            HTTP_X_WEBHOOK_SIGNATURE=signature,
        )


class WebsiteTests(ConnectorFixture):
    def test_signed_intake_replay_conflict_and_duplicate_detection(self):
        self.assertNotIn(self.secret.encode(), self.conn.sealed_credentials)
        self.assertEqual(self.send("one", "202-555-0190", secret="incorrect").status_code, 403)
        self.assertEqual(self.send("one", "202-555-0190", timestamp=0).status_code, 403)
        self.assertEqual(self.send("one", "202-555-0190").json()["status"], "accepted")
        self.assertEqual(self.send("one", "202-555-0191").status_code, 409)
        self.assertEqual(self.send("one", "202-555-0190").status_code, 200)
        self.assertEqual(self.send("two", "(202) 555-0190").json()["status"], "duplicate")
        self.assertEqual(Lead.objects.filter(agency=self.conn.agency).count(), 1)
        self.assertEqual(OutboxEvent.objects.filter(agency=self.conn.agency, type="lead.created").count(), 1)
        self.assertEqual(Receipt.objects.count(), 2)


class MockConnectorTests(SimpleTestCase):
    def test_provider_outage_and_idempotency_header(self):
        def provider(request):
            self.assertEqual(request.headers["Idempotency-Key"], "test-delivery")
            return httpx.Response(503)

        connector = SandboxConnector(httpx.MockTransport(provider))
        with self.assertRaises(TemporaryProviderFailure):
            connector.deliver({"message": "fixture"}, idempotency_key="test-delivery")


class DeliveryTests(ConnectorFixture):

    def test_consent_rechecked_before_sandbox_retry(self):
        from uuid import uuid4

        from django.core.exceptions import PermissionDenied

        from .services import change_consent, dispatch_sandbox, prepare_sandbox_delivery

        member = self.conn.service_member
        subject = uuid4()
        with self.assertRaises(PermissionDenied):
            prepare_sandbox_delivery(member, self.conn.pk, subject, "reminder", "first", {"message": "test"})
        change_consent(member, self.conn.pk, subject, "reminder", True)
        first = prepare_sandbox_delivery(member, self.conn.pk, subject, "reminder", "first", {"message": "test"})
        same = prepare_sandbox_delivery(member, self.conn.pk, subject, "reminder", "first", {"message": "test"})
        self.assertEqual(first.pk, same.pk)
        outage = SandboxConnector(httpx.MockTransport(lambda _: httpx.Response(503)))
        attempted = dispatch_sandbox(first.pk, outage)
        self.assertEqual(attempted.attempts, 1)
        self.assertEqual(attempted.status, "pending")
        change_consent(member, self.conn.pk, subject, "reminder", False)
        from django.utils import timezone

        type(first).objects.filter(pk=first.pk).update(available_at=timezone.now())
        self.assertEqual(dispatch_sandbox(first.pk, outage).status, "cancelled")


class CenterTests(ConnectorFixture):
    def test_mock_setup_shows_connection_status_without_returning_secrets(self):
        from django.test import override_settings

        from apps.agencies.models import Agency, Membership
        from apps.platform_core.models import ModuleEntitlement

        other = Agency.objects.create(name="Outside studio")
        user = get_user_model().objects.create_user("outside-center")
        Membership.objects.create(agency=other, user=user, role="owner")
        workspace = self.conn.agency
        endpoint = f"/api/v1/workspaces/{workspace.pk}/integrations/"
        browser = self.client
        browser.force_login(self.conn.service_member.user)
        with override_settings(SANDBOX_COMMUNICATIONS_ENABLED=True):
            item = browser.post(endpoint, {"provider": "whatsapp"}, content_type="application/json")
            self.assertEqual(item.status_code, 201)
            self.assertIsNone(item.json()["generated_secret"])
            response = browser.post(f"{endpoint}{item.json()['id']}/test/", {}, content_type="application/json")
            self.assertEqual(response.status_code, 200)
            self.assertIn("Mock transport test passed", response.json()["status"])
            self.assertIn("Mock", [row["mode"] for row in browser.get(endpoint).json()["connections"]])
            browser.force_login(user)
            self.assertEqual(browser.get(endpoint).status_code, 404)

    def test_normalized_sandbox_intake_is_provider_bound_and_replay_safe(self):
        self.client.force_login(self.conn.service_member.user)
        endpoint = f"/api/v1/workspaces/{self.conn.agency_id}/integrations/"
        with self.settings(SANDBOX_COMMUNICATIONS_ENABLED=True):
            for index, provider in enumerate(("lead_ads", "webhook")):
                with self.subTest(provider=provider):
                    configured = self.client.post(endpoint, {"provider": provider}, content_type="application/json")
                    self.assertEqual(configured.status_code, 201)
                    self.secret = configured.json()["generated_secret"]
                    self.assertTrue(self.secret)
                    connection_id = configured.json()["id"]
                    self.route = f"/api/v1/integrations/sandbox/{provider}/{connection_id}/"
                    phone = f"202-555-016{index}"
                    self.assertEqual(self.send("delivery", phone, secret="wrong").status_code, 403)
                    self.assertEqual(self.send("delivery", phone).status_code, 202)
                    self.assertEqual(self.send("delivery", phone).status_code, 200)
                    self.assertEqual(Receipt.objects.filter(connection_id=connection_id).count(), 1)
                    self.client.post(f"{endpoint}{connection_id}/disable/", {}, content_type="application/json")
                    self.assertEqual(self.send("fresh", phone).status_code, 404)

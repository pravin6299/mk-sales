from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.agencies.models import Agency, Membership
from apps.crm.models import Lead

from .models import AuditEntry, ModuleEntitlement, OutboxEvent


class FoundationTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.owner = user_model.objects.create_user("foundation-owner")
        self.other = user_model.objects.create_user("another-owner")
        self.staff = user_model.objects.create_user("foundation-sales")
        self.agency = Agency.objects.create(name="MK Publicity Demo")
        self.other_agency = Agency.objects.create(name="Sample Creative Studio")
        Membership.objects.create(user=self.owner, agency=self.agency, role="owner")
        Membership.objects.create(user=self.other, agency=self.other_agency, role="owner")
        Membership.objects.create(user=self.staff, agency=self.agency, role="sales")
        ModuleEntitlement.objects.bulk_create([
            ModuleEntitlement(agency=agency, module="crm", enabled=True, allocated=True)
            for agency in (self.agency, self.other_agency)
        ])
        ModuleEntitlement.objects.create(
            agency=self.agency, module="delivery", enabled=True, allocated=True,
        )
        self.api = APIClient(enforce_csrf_checks=True)
        self.url = reverse("api_module", args=[self.agency.pk, "crm"])

    def authenticate(self, user):
        self.api.force_login(user)
        response = self.api.get(reverse("api_csrf"))
        return {"HTTP_X_CSRFTOKEN": response.json()["csrf_token"]}

    def test_session_requires_auth_and_shows_only_member_workspaces(self):
        self.assertEqual(self.api.get(reverse("api_session")).status_code, 401)
        self.authenticate(self.owner)
        workspaces = self.api.get(reverse("api_session")).json()["workspaces"]
        self.assertEqual([row["id"] for row in workspaces], [str(self.agency.pk)])

    def test_module_mutation_requires_membership_permission_and_csrf(self):
        token = self.authenticate(self.other)
        self.assertEqual(self.api.get(reverse("api_overview", args=[self.agency.pk])).status_code, 404)
        self.assertEqual(self.api.patch(self.url, {}, format="json", **token).status_code, 404)
        token = self.authenticate(self.staff)
        self.assertEqual(self.api.patch(self.url, {}, format="json", **token).status_code, 403)
        self.authenticate(self.owner)
        self.assertEqual(self.api.patch(self.url, {}, format="json").status_code, 403)

    def test_disable_hides_leads_stops_writes_and_preserves_data(self):
        self.client.force_login(self.owner)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("lead_create"), {
                "name": "Pilot lead", "phone": "202-555-0188", "source": "website",
            })
        lead = Lead.objects.get()
        self.assertTrue(OutboxEvent.objects.filter(agency=self.agency, subject_id=lead.pk).exists())
        token = self.authenticate(self.owner)
        response = self.api.patch(self.url, {"enabled": False, "revision": 1}, format="json", **token)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["effective_modules"], [])
        self.assertEqual(self.client.get(reverse("lead_detail", args=[lead.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("lead_create")).status_code, 403)
        self.assertNotContains(self.client.get(reverse("notifications")), lead.name)
        self.assertTrue(Lead.objects.filter(pk=lead.pk).exists())
        self.assertTrue(AuditEntry.objects.filter(agency=self.agency, action="module.changed").exists())
        self.assertEqual(self.api.patch(
            self.url, {"enabled": True, "revision": 1}, format="json", **token,
        ).status_code, 412)
        self.assertEqual(self.api.patch(
            self.url, {"enabled": True, "revision": 2}, format="json", **token,
        ).status_code, 200)
        self.assertEqual(self.client.get(reverse("lead_detail", args=[lead.pk])).status_code, 200)

    def test_postgresql_rejects_cross_workspace_assignee(self):
        from django.db import IntegrityError, connection, transaction

        if connection.vendor != "postgresql":
            self.skipTest("PostgreSQL composite foreign key test")
        other_membership = Membership.objects.get(user=self.other)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Lead.objects.create(
                agency=self.agency, assignee=other_membership, name="Invalid scoped lead",
                phone="202-555-0198", normalized_phone="2025550198",
            )
            with connection.cursor() as cursor:
                cursor.execute("SET CONSTRAINTS lead_assignee_same_agency IMMEDIATE")

    def test_background_consumer_replay_keeps_one_notification_and_receipt(self):
        from apps.notifications.models import Notification

        from .models import ConsumerReceipt
        from .tasks import deliver_lead_created

        self.client.force_login(self.owner)
        self.client.post(reverse("lead_create"), {
            "name": "Queued lead", "phone": "202-555-0148", "source": "website",
        })
        event = OutboxEvent.objects.get()
        self.assertEqual(Notification.objects.count(), 0)
        deliver_lead_created.run(str(event.pk))
        deliver_lead_created.run(str(event.pk))
        self.assertEqual(Notification.objects.filter(recipient__agency=self.agency).count(), 1)
        self.assertEqual(ConsumerReceipt.objects.filter(event=event).count(), 2)


class AllocationTests(TestCase):
    def test_signed_allocation_is_idempotent_and_revocation_preserves_workspace(self):
        import hashlib
        import hmac
        import json
        import time
        from uuid import uuid4

        allocation_id = uuid4()
        url = reverse("api_allocation_apply")
        timestamp = str(int(time.time()))
        key = "temporary-test-signing-key"
        snapshot = {"allocation_id": str(allocation_id), "revision": 1, "name": "Pilot", "modules": ["crm"]}

        def send(data, signed=True):
            body = json.dumps(data)
            signature = hmac.new(
                key.encode(), f"{timestamp}.{body}".encode(), hashlib.sha256,
            ).hexdigest()
            return self.client.post(
                url, body, content_type="application/json", HTTP_X_PLATFORM_TIMESTAMP=timestamp,
                HTTP_X_PLATFORM_SIGNATURE=signature if signed else "invalid",
            )

        with self.settings(PLATFORM_PROVISIONING_KEY=key):
            self.assertEqual(send(snapshot, signed=False).status_code, 403)
            self.assertEqual(Agency.objects.count(), 0)
            first = send(snapshot)
            self.assertEqual(first.status_code, 200)
            self.assertEqual(send(snapshot).json(), first.json())
            self.assertEqual(send({**snapshot, "name": "Differs"}).status_code, 409)
            self.assertEqual(send({**snapshot, "revision": 2, "modules": []}).status_code, 200)
            self.assertEqual(send(snapshot).status_code, 409)
        agency = Agency.objects.get(allocation_id=allocation_id)
        self.assertEqual(str(agency.pk), first.json()["workspace_id"])
        self.assertFalse(ModuleEntitlement.objects.get(agency=agency).allocated)
        self.assertEqual(AuditEntry.objects.filter(agency=agency, action="allocation.applied").count(), 2)


class PilotLifecycleTests(TestCase):
    def test_suspended_projection_preserves_data_and_removes_module_access(self):
        from uuid import uuid4

        from apps.platform_core.provisioning import apply_snapshot
        from apps.platform_core.services import available_modules

        allocation = uuid4()
        agency = apply_snapshot(allocation_id=allocation, revision=1, name="Pilot", modules=["crm"])
        self.assertEqual(available_modules(agency.pk), {"crm"})
        apply_snapshot(allocation_id=allocation, revision=2, name="Pilot", modules=["crm"],
                       lifecycle="suspended", subscription_status="past_due")
        self.assertEqual(available_modules(agency.pk), set())
        self.assertTrue(ModuleEntitlement.objects.get(agency=agency, module="crm").allocated)
        apply_snapshot(allocation_id=allocation, revision=3, name="Pilot", modules=["crm"],
                       lifecycle="active", subscription_status="active")
        self.assertEqual(available_modules(agency.pk), {"crm"})

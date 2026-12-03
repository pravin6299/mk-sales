from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.agencies.models import Agency, Membership
from apps.notifications.models import LeadCreatedEvent, Notification
from apps.notifications.services import dispatch_event

from apps.platform_core.models import ModuleEntitlement

from .models import Lead


class WorkspaceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.owner = User.objects.create_user("pilot-owner")
        cls.other = User.objects.create_user("studio-owner")
        cls.sales = User.objects.create_user("pilot-sales")
        cls.pilot = Agency.objects.create(name="MK Publicity Demo")
        cls.studio = Agency.objects.create(name="Sample Creative Studio")
        for agency in (cls.pilot, cls.studio):
            ModuleEntitlement.objects.create(agency=agency, module="crm", allocated=True, enabled=True)
        cls.owner_member = Membership.objects.create(agency=cls.pilot, user=cls.owner, role="owner")
        cls.other_member = Membership.objects.create(agency=cls.studio, user=cls.other, role="owner")
        cls.sales_member = Membership.objects.create(agency=cls.pilot, user=cls.sales, role="sales")

    def setUp(self):
        self.client.force_login(self.owner)

    def create_lead(self, **fields):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(reverse("lead_create"), {
                "name": "Fictional inquiry", "phone": "202-555-0101", "source": "website",
                **fields,
            })

    @override_settings(DEBUG=True)
    def test_signup_create_workspace_and_sign_out(self):
        self.client.logout()
        password = "fairly-long-demo-password-9427"
        signup = self.client.post(reverse("signup"), {
            "username": "new-owner", "password1": password, "password2": password,
        })
        self.assertRedirects(signup, reverse("workspace_create"))
        create = self.client.post(reverse("workspace_create"), {"name": "New Workspace"})
        self.assertRedirects(create, reverse("dashboard"))
        self.assertContains(self.client.get(reverse("dashboard")), "New Workspace")
        self.assertTrue(Membership.objects.filter(user__username="new-owner", role="owner").exists())
        self.assertRedirects(self.client.post(reverse("logout")), reverse("login"))

    def test_lead_workflow(self):
        result = self.create_lead(assignee=self.sales_member.pk, follow_up="2027-01-12")
        lead = Lead.objects.get()
        self.assertRedirects(result, reverse("lead_detail", args=[lead.pk]))
        self.assertEqual(lead.assignee, self.sales_member)
        self.assertContains(self.client.get(reverse("leads"), {"q": "Fictional"}), lead.name)
        self.assertContains(self.client.get(reverse("leads"), {"status": "closed"}), "0 matching leads")
        self.assertContains(self.client.get(reverse("dashboard")), lead.name)
        self.assertContains(self.client.get(reverse("lead_edit", args=[lead.pk])), "2027-01-12")
        self.client.force_login(self.sales)
        result = self.client.post(reverse("lead_edit", args=[lead.pk]), {
            "name": lead.name, "phone": lead.phone, "source": lead.source, "status": "qualified",
            "follow_up": "2027-01-12",
        })
        self.assertRedirects(result, reverse("lead_detail", args=[lead.pk]))
        lead.refresh_from_db()
        self.assertEqual(lead.status, "qualified")
        self.assertEqual(self.client.post(reverse("lead_archive", args=[lead.pk])).status_code, 403)
        self.client.force_login(self.owner)
        self.assertRedirects(self.client.post(reverse("lead_archive", args=[lead.pk])), reverse("leads"))
        self.assertEqual(self.client.get(reverse("lead_detail", args=[lead.pk])).status_code, 404)

    def test_other_workspace_cannot_access_lead_or_alert(self):
        self.create_lead()
        lead = Lead.objects.get()
        alert = Notification.objects.get()
        self.assertEqual(alert.recipient, self.owner_member)
        self.client.force_login(self.other)
        self.assertNotContains(self.client.get(reverse("leads")), lead.name)
        self.assertEqual(self.client.get(reverse("lead_detail", args=[lead.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("lead_edit", args=[lead.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("lead_archive", args=[lead.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("notification_read", args=[alert.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("workspace_switch", args=[self.pilot.pk])).status_code, 404)
        self.assertNotContains(self.client.get(reverse("notifications")), lead.name)

    def test_duplicate_phone_and_cross_workspace_assignee(self):
        self.create_lead()
        self.assertContains(self.create_lead(phone="(202) 555-0101"), "already in use")
        self.assertContains(self.create_lead(
            phone="202-555-0102", assignee=self.other_member.pk,
        ), "Select a valid choice")
        self.assertEqual(Lead.objects.count(), 1)
        self.client.force_login(self.other)
        self.assertEqual(self.create_lead().status_code, 302)
        self.assertEqual(Lead.objects.count(), 2)

    def test_notification_is_idempotent_and_can_be_read(self):
        self.create_lead()
        event = LeadCreatedEvent.objects.get()
        dispatch_event(event.pk)
        alert = Notification.objects.get()
        self.assertContains(self.client.get(reverse("notifications")), "1 unread")
        self.assertRedirects(
            self.client.post(reverse("notification_read", args=[alert.pk])),
            reverse("lead_detail", args=[event.lead_id]),
        )
        alert.refresh_from_db()
        self.assertIsNotNone(alert.read_at)

    @override_settings(DEBUG=True)
    def test_inactive_membership_cannot_remain_active_workspace(self):
        self.client.get(reverse("dashboard"))
        self.owner_member.active = False
        self.owner_member.save(update_fields=["active"])
        self.assertRedirects(self.client.get(reverse("dashboard")), reverse("workspace_create"))
        self.assertEqual(self.client.get(reverse("leads")).status_code, 403)

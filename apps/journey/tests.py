from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.agencies.models import Agency, Membership
from apps.crm.models import Lead
from apps.flowengine.models import Execution
from apps.flowengine.services import save_definition, set_enabled
from apps.platform_core.models import ModuleEntitlement, OutboxEvent
from apps.platform_core.tasks import deliver_flow_event

from .models import Invoice, Payment, Project


@override_settings(SANDBOX_LEDGER_ENABLED=True)
class BusinessJourneyTest(TestCase):
    def setUp(self):
        self.agency = Agency.objects.create(name="Journey pilot")
        self.owner = get_user_model().objects.create_user(username="journey-owner")
        self.member = Membership.objects.create(agency=self.agency, user=self.owner, role="owner")
        ModuleEntitlement.objects.bulk_create([
            ModuleEntitlement(agency=self.agency, module=module, allocated=True, enabled=True)
            for module in ("crm", "delivery", "finance", "automation")
        ])
        self.api = APIClient()
        self.api.force_login(self.owner)
        self.url = f"/api/v1/workspaces/{self.agency.pk}/journey/"

    def command(self, command, **payload):
        result = self.api.post(f"{self.url}{command}/", payload, format="json")
        self.assertEqual(result.status_code, 200, result.content)
        return result.json()["id"]

    def test_connected_journey_and_sandbox_ledger_replay(self):
        today = timezone.localdate().isoformat()
        lead = self.command("capture", name="Buyer", phone="202-555-0110", follow_up=today)
        self.assertEqual(Lead.objects.get(pk=lead).follow_up.isoformat(), today)
        deal = self.command("open", title="Pilot proposal", lead_id=lead)
        self.assertEqual(deal, self.command("open", title="Pilot proposal", lead_id=lead))
        quote = self.command("quote", deal_id=deal, description="Design", amount="125.00", expires_on=today)
        project = self.command("win", deal_id=deal, quote_id=quote, company="Client LLC", project_title="Design")
        self.assertEqual(Project.objects.get(pk=project).client.company, "Client LLC")
        staff = get_user_model().objects.create_user(username="journey-staff")
        assignee = Membership.objects.create(agency=self.agency, user=staff, role="team")
        task = self.command("task", deal_id=deal, title="Design markup", assignee_id=assignee.pk)
        task_url = f"/api/v1/workspaces/{self.agency.pk}/my-tasks/"
        self.assertEqual(self.api.post(f"{task_url}{task}/complete/").status_code, 404)
        self.api.force_login(staff)
        self.assertEqual(self.api.get(task_url).json()[0]["title"], "Design markup")
        self.assertEqual(self.api.post(f"{task_url}{task}/complete/").status_code, 200)
        self.api.force_login(self.owner)
        deliverable = self.command("submit", deal_id=deal, description="Version one")
        self.command("approve", deal_id=deal, deliverable_id=deliverable, evidence="Client confirmation")
        reminder = save_definition(
            self.member, name="Invoice due", action="invoice.remind", condition={},
            parameters={}, delay_seconds=0,
        )
        set_enabled(self.member, reminder.pk, True)
        invoice = self.command("invoice", deal_id=deal, deliverable_id=deliverable)
        invoice_event = OutboxEvent.objects.get(type="invoice.created", subject_id=invoice)
        deliver_flow_event.run(invoice_event.pk)
        self.assertEqual(Execution.objects.get(event=invoice_event).status, Execution.Status.PENDING)
        self.assertEqual(invoice, self.command("invoice", deal_id=deal, deliverable_id=deliverable))
        payment = self.command("payment", deal_id=deal, reference="demo-part", amount="25.00")
        self.assertEqual(payment, self.command("payment", deal_id=deal, reference="demo-part", amount="25.00"))
        response = self.api.post(self.url + "payment/", {
            "deal_id": deal, "reference": "demo-overflow", "amount": "100.01",
        }, format="json")
        self.assertEqual(response.status_code, 409)
        self.command("payment", deal_id=deal, reference="demo-final", amount="100.00")
        self.assertEqual(Execution.objects.get(event=invoice_event).status, Execution.Status.CANCELLED)
        self.assertEqual(Payment.objects.count(), 2)
        self.assertEqual(Invoice.objects.count(), 1)
        self.assertEqual(self.api.get(self.url, {"deal": deal}).json()["selected"]["project"]["invoice"]["balance"], "0.00")
        self.assertEqual(OutboxEvent.objects.filter(type="payment.received").count(), 2)
        outsider = get_user_model().objects.create_user(username="other-owner")
        Membership.objects.create(agency=Agency.objects.create(name="Other"), user=outsider, role="owner")
        self.api.force_login(outsider)
        self.assertEqual(self.api.get(self.url, {"deal": deal}).status_code, 404)
        self.assertEqual(self.api.post(self.url + "payment/", {
            "deal_id": deal, "reference": "intrusion", "amount": "1",
        }, format="json").status_code, 404)


@override_settings(SANDBOX_LEDGER_ENABLED=True)
class RecurringInvoiceTests(TestCase):
    def test_schedule_emits_once_and_only_issues_with_current_revision(self):
        from datetime import timedelta
        from decimal import Decimal

        from apps.flowengine.services import execute_due
        from apps.portal.tests import project_fixture
        from .models import Deliverable
        from .recurring import TRIGGER, configure, emit_monthly_events

        owner = get_user_model().objects.create_user("recurring-owner")
        agency = Agency.objects.create(name="Recurring pilot")
        member = Membership.objects.create(agency=agency, user=owner, role="owner")
        for module in ("crm", "delivery", "automation", "finance"):
            ModuleEntitlement.objects.create(agency=agency, module=module, allocated=True, enabled=True)
        project = project_fixture(agency)
        deliverable = Deliverable.objects.create(project=project, version=1, description="proof",
                                                  accepted_by=owner, accepted_at=timezone.now())
        Invoice.objects.create(project=project, deliverable=deliverable, number="FIXTURE", amount="125", currency="INR")
        today = timezone.localdate()
        due = today.replace(day=min(28, today.day))
        rule = save_definition(member, name="Monthly invoice", action="invoice.recurring.issue", condition={},
                               parameters={}, delay_seconds=0)
        set_enabled(member, rule.pk, True)
        schedule = configure(member, project.deal_id, Decimal(40), due.day, due - timedelta(days=1), None, True)
        emit_monthly_events.run()
        emit_monthly_events.run()
        first = OutboxEvent.objects.get(type=TRIGGER, subject_id=schedule.pk)
        deliver_flow_event.run(first.pk)
        old_run = Execution.objects.get(event=first)
        configure(member, project.deal_id, Decimal(45), due.day, due - timedelta(days=1), None, True)
        self.assertEqual(Execution.objects.get(pk=old_run.pk).status, Execution.Status.CANCELLED)
        emit_monthly_events.run()
        event = OutboxEvent.objects.filter(type=TRIGGER, subject_id=schedule.pk).latest("aggregate_version")
        deliver_flow_event.run(event.pk)
        run = Execution.objects.get(event=event)
        execute_due(run.pk)
        execute_due(run.pk)
        self.assertEqual(Invoice.objects.get(project=project, recurring_on=due).amount, Decimal(45))
        self.assertEqual(Invoice.objects.filter(project=project).count(), 2)

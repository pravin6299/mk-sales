from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import OperationalError, connection, connections, transaction
from django.test import TestCase, TransactionTestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.agencies.models import Agency, Membership
from apps.crm.models import Lead
from apps.platform_core.models import ConsumerReceipt, ModuleEntitlement, OutboxEvent
from apps.platform_core.services import record_domain_change
from apps.platform_core.tasks import deliver_lead_created, publish_pending

from .models import Definition, Execution, Step
from .registry import actions
from .services import execute_due, save_definition, set_enabled


def setup_workspace():
    agency = Agency.objects.create(name="Automation pilot")
    users = get_user_model()
    owner = Membership.objects.create(
        agency=agency, user=users.objects.create_user(username="automation-owner"), role="owner",
    )
    sales = Membership.objects.create(
        agency=agency, user=users.objects.create_user(username="automation-sales"), role="sales",
    )
    ModuleEntitlement.objects.bulk_create([
        ModuleEntitlement(agency=agency, module=module, allocated=True, enabled=True)
        for module in ("crm", "automation")
    ])
    return owner, sales


def configure(owner, assignee, delay=0):
    rule = save_definition(
        owner, name="Website leads", action="lead.assign",
        condition={"field": "source", "equals": "website"}, parameters={"assignee": assignee.pk},
        delay_seconds=delay,
    )
    set_enabled(owner, rule.pk, True)
    return rule


@transaction.atomic
def create_event(owner, source="website", phone="5550125"):
    lead = Lead.objects.create(
        agency_id=owner.agency_id, name="Inbound", source=source, phone=phone, normalized_phone=phone,
    )
    event = record_domain_change(
        agency_id=owner.agency_id, actor_id=owner.user_id, event_type="lead.created",
        subject_id=lead.pk, aggregate_version=1, data={"source": source},
    )
    return lead, event


class EngineTests(TestCase):
    def setUp(self):
        self.owner, self.sales = setup_workspace()

    def test_versioned_delivery_is_deduplicated(self):
        rule = configure(self.owner, self.sales)
        lead, event = create_event(self.owner)
        deliver_lead_created.run(event.pk)
        deliver_lead_created.run(event.pk)
        run = Execution.objects.get(event=event)
        execute_due(run.pk)
        execute_due(run.pk)
        lead.refresh_from_db()
        self.assertEqual(lead.assignee, self.sales)
        self.assertEqual(OutboxEvent.objects.filter(type="lead.assigned").count(), 1)
        self.assertEqual(Step.objects.get(execution=run).outcome, Execution.Status.SUCCEEDED)
        self.assertEqual(ConsumerReceipt.objects.filter(event=event, consumer="flowengine").count(), 1)
        updated = save_definition(
            self.owner, name=rule.name, action="lead.rotate", condition={}, parameters={},
            delay_seconds=0, definition_id=rule.pk,
        )
        self.assertEqual(updated.version.number, 2)
        self.assertEqual(run.version.number, 1)

    def test_delay_cancellation_and_deadline(self):
        rule = configure(self.owner, self.sales, delay=300)
        lead, event = create_event(self.owner)
        deliver_lead_created.run(event.pk)
        run = Execution.objects.get(event=event)
        execute_due(run.pk)
        self.assertFalse(Step.objects.exists())
        set_enabled(self.owner, rule.pk, False)
        self.assertEqual(Execution.objects.get(pk=run.pk).status, Execution.Status.CANCELLED)
        self.assertIsNone(Lead.objects.get(pk=lead.pk).assignee_id)

        set_enabled(self.owner, rule.pk, True)
        _, expiring = create_event(self.owner, phone="5550126")
        deliver_lead_created.run(expiring.pk)
        run = Execution.objects.get(event=expiring)
        Execution.objects.filter(pk=run.pk).update(
            deadline_at=timezone.now() - timedelta(seconds=1),
            available_at=timezone.now() - timedelta(seconds=2),
        )
        execute_due(run.pk)
        self.assertEqual(Step.objects.get(execution=run).code, "deadline_exceeded")

    def test_transient_failures_recover_via_managed_dead_retry(self):
        configure(self.owner, self.sales)
        lead, event = create_event(self.owner)
        deliver_lead_created.run(event.pk)
        run = Execution.objects.get(event=event)
        with patch.dict(actions, {"lead.assign": type(actions["lead.assign"])(
            "lead.created", "Assignment", actions["lead.assign"].validate,
            lambda *_: (_ for _ in ()).throw(OperationalError()),
        )}):
            for attempt in range(5):
                Execution.objects.filter(pk=run.pk).update(available_at=timezone.now())
                execute_due(run.pk)
                run.refresh_from_db()
                if attempt < 4:
                    self.assertGreater(run.available_at, timezone.now())
        self.assertEqual(run.status, Execution.Status.DEAD)
        client = APIClient()
        client.force_login(self.owner.user)
        route = f"/api/v1/workspaces/{self.owner.agency_id}/automations/executions/{run.pk}/retry/"
        self.assertEqual(client.post(route).status_code, 202)
        execute_due(run.pk)
        self.assertEqual(Lead.objects.get(pk=lead.pk).assignee_id, self.sales.pk)
        self.assertEqual(Step.objects.filter(execution=run).count(), 6)

    def test_stale_publish_replays_and_dry_run_has_no_writes(self):
        configure(self.owner, self.sales)
        _, event = create_event(self.owner)
        OutboxEvent.objects.filter(pk=event.pk).update(published_at=timezone.now() - timedelta(minutes=6))
        with patch.object(deliver_lead_created, "apply_async") as send:
            publish_pending.run()
            send.assert_called_once_with(args=[str(event.pk)], retry=False)
        client = APIClient()
        client.force_login(self.owner.user)
        route = f"/api/v1/workspaces/{self.owner.agency_id}/automations/"
        response = client.post(f"{route}dry-run/", {
            "rule": {"name": "Test", "action": "lead.assign", "parameters": {"assignee": self.sales.pk}},
            "sample": {"source": "website"},
        }, format="json")
        self.assertEqual(response.json(), {"matches": True, "action": "Assign new lead"})
        self.assertEqual(Execution.objects.count(), 0)
        self.assertEqual(Definition.objects.count(), 1)
        client.force_login(self.sales.user)
        self.assertEqual(client.get(route).status_code, 403)
        client.force_login(self.owner.user)
        other = Agency.objects.create(name="Separate workspace")
        self.assertEqual(client.get(f"/api/v1/workspaces/{other.pk}/automations/").status_code, 404)


class ConcurrentDeliveryTests(TransactionTestCase):
    def test_postgresql_duplicate_workers_commit_one_step(self):
        if connection.vendor != "postgresql":
            self.skipTest("PostgreSQL row locking required")
        owner, sales = setup_workspace()
        configure(owner, sales)
        _, event = create_event(owner)

        def consume():
            try:
                deliver_lead_created.run(event.pk)
                execute_due(Execution.objects.get(event=event).pk)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda _: consume(), range(2)))
        self.assertEqual(Execution.objects.filter(event=event).count(), 1)
        self.assertEqual(Step.objects.filter(execution__event=event).count(), 1)


class EntitlementCancellationTests(TestCase):
    def test_pending_actions_cancel_when_module_is_revoked(self):
        from apps.platform_core.services import set_module_enabled

        owner, sales = setup_workspace()
        configure(owner, sales, delay=60)
        _, event = create_event(owner)
        deliver_lead_created.run(event.pk)
        set_module_enabled(owner, "automation", False, 1)
        step = Execution.objects.get(event=event)
        self.assertEqual(step.status, Execution.Status.CANCELLED)
        self.assertEqual(step.error, "entitlement_revoked")


class VisualFlowTests(TestCase):
    def test_draft_publish_branch_delay_and_human_approval_share_execution(self):
        from apps.flowengine.services import decide_execution

        owner, sales = setup_workspace()
        ModuleEntitlement.objects.create(agency=owner.agency, module="visual_automation", allocated=True, enabled=True)
        client = APIClient()
        client.force_login(owner.user)
        path = f"/api/v1/workspaces/{owner.agency_id}/automations/graphs/"
        def node(identifier, kind, **config):
            return {"id": identifier, "type": kind, "config": config, "x": 0, "y": 0}

        graph = {"name": "Website gate", "nodes": [
            node("start", "trigger", key="lead.created"), node("branch", "branch", field="source", equals="website"),
            node("delay", "delay", seconds=30), node("approval", "approval", prompt="Assign this lead?"),
            node("yesAction", "action", key="lead.assign", parameters={"assignee": sales.pk}),
            node("noAction", "action", key="lead.rotate"),
        ], "edges": [
            {"source": "start", "target": "branch", "port": "next"},
            {"source": "branch", "target": "delay", "port": "yes"},
            {"source": "branch", "target": "noAction", "port": "no"},
            {"source": "delay", "target": "approval", "port": "next"},
            {"source": "approval", "target": "yesAction", "port": "next"},
        ]}
        # Construct the dry run through the same endpoint as the visual editor.
        predicted = client.post(path, {"mode": "dry-run", "graph": graph, "sample": {"source": "website"}}, format="json")
        self.assertEqual(predicted.status_code, 200, predicted.content)
        self.assertEqual([row["type"] for row in predicted.json()["steps"]], ["delay", "approval", "action"])
        self.assertFalse(Execution.objects.exists())
        draft = client.post(path, {"mode": "draft", "graph": graph}, format="json").json()["id"]
        self.assertIsNone(Definition.objects.get(pk=draft).version_id)
        published = client.post(path, {"id": draft, "mode": "publish", "graph": graph}, format="json")
        self.assertEqual(published.status_code, 200, published.content)
        set_enabled(owner, draft, True)
        lead, event = create_event(owner)
        deliver_lead_created.run(event.pk)
        run = Execution.objects.get(event=event)
        execute_due(run.pk)
        self.assertEqual(Execution.objects.get(pk=run.pk).cursor, 1)
        Execution.objects.filter(pk=run.pk).update(available_at=timezone.now())
        execute_due(run.pk)
        self.assertEqual(Execution.objects.get(pk=run.pk).status, Execution.Status.WAITING)
        self.assertIsNone(Lead.objects.get(pk=lead.pk).assignee)
        self.assertTrue(decide_execution(owner, run.pk, True))
        execute_due(run.pk)
        self.assertEqual(Lead.objects.get(pk=lead.pk).assignee, sales)
        self.assertEqual(Execution.objects.get(pk=run.pk).status, Execution.Status.SUCCEEDED)
        self.assertEqual(Step.objects.filter(execution=run).count(), 4)

    def test_visual_cycle_is_rejected(self):
        owner, _ = setup_workspace()
        ModuleEntitlement.objects.create(agency=owner.agency, module="visual_automation", allocated=True, enabled=True)
        client = APIClient()
        client.force_login(owner.user)
        response = client.post(f"/api/v1/workspaces/{owner.agency_id}/automations/graphs/", {
            "mode": "publish", "graph": {"name": "Cycle", "nodes": [
                {"id": "start", "type": "trigger", "x": 0, "y": 0, "config": {"key": "lead.created"}},
                {"id": "loop", "type": "action", "x": 0, "y": 0, "config": {"key": "lead.rotate"}},
            ], "edges": [
                {"source": "start", "target": "loop"},
                {"source": "loop", "target": "loop"},
            ]},
        }, format="json")
        self.assertEqual(response.status_code, 400)


class EmergencyPauseTests(TestCase):
    def test_pending_and_buffered_events_do_not_run_when_resuming(self):
        from apps.flowengine.services import set_workspace_pause

        owner, sales = setup_workspace()
        configure(owner, sales, delay=60)
        _, first = create_event(owner)
        deliver_lead_created.run(first.pk)
        set_workspace_pause(owner, True)
        self.assertEqual(Execution.objects.get(event=first).status, Execution.Status.CANCELLED)
        _, buffered = create_event(owner, phone="5550425")
        set_workspace_pause(owner, False)
        deliver_lead_created.run(buffered.pk)
        self.assertFalse(Execution.objects.filter(event=buffered).exists())
        _, later = create_event(owner, phone="5550426")
        deliver_lead_created.run(later.pk)
        self.assertEqual(Execution.objects.get(event=later).status, Execution.Status.PENDING)

from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth.models import Permission
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.agencies.models import Agency, Membership
from apps.campaigns.services import create_campaign
from apps.flowengine.models import Execution
from apps.flowengine.services import execute_due, receive_event, save_definition, set_enabled
from apps.journey import services as journey
from apps.platform_core.models import ModuleEntitlement, OutboxEvent
from apps.portal.models import AccessGrant, ProjectShare
from apps.portal.services import share_review
from apps.procurement import services as procurement

from .seed_pilot_readiness import ACCOUNTS, WORKSPACE

LAB = "Pilot Operations Lab"


class Command(BaseCommand):
    help = "Seed a separate fictional operations workspace using the existing pilot accounts."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG or not settings.SANDBOX_LEDGER_ENABLED:
            raise CommandError("The operations fixture requires the local sandbox.")
        pilot = Agency.objects.filter(name=WORKSPACE).first()
        if not pilot:
            raise CommandError("Seed the pilot accounts before creating the operations workspace.")
        if Agency.objects.filter(name=LAB).exists():
            self.stdout.write("The Operations Lab already exists. Existing records were retained.")
            return
        agency = Agency.objects.create(name=LAB, timezone=pilot.timezone)
        seats = {}
        for key, (username, role) in ACCOUNTS.items():
            base = Membership.objects.get(agency=pilot, user__username=username, active=True)
            seats[key] = Membership.objects.create(agency=agency, user_id=base.user_id, role=role)
        seats["vendor"].permissions.add(Permission.objects.get(content_type__app_label="procurement", codename="change_purchaseorder"))
        ModuleEntitlement.objects.bulk_create([
            ModuleEntitlement(agency=agency, module=module, allocated=True, enabled=True)
            for module in ModuleEntitlement.objects.filter(agency=pilot, enabled=True, allocated=True).values_list("module", flat=True)
        ])
        owner, manager, designer, finance = (seats[k] for k in ("owner", "manager", "designer", "finance"))
        today = timezone.localdate()
        journey.capture_lead(owner, "Oakline Product Inquiry", "202-555-0181", today + timedelta(days=2))
        journey.capture_lead(seats["sales"], "Terracotta Retail Follow-up", "202-555-0182", today)

        def prepare(name, phone, value, convert=True):
            lead = journey.capture_lead(owner, name, phone, today)
            deal = journey.open_deal(owner, lead.pk, name)
            quote = journey.quote_deal(owner, deal.pk, f"{name} quotation", Decimal(value), today + timedelta(days=7))
            return (deal, journey.win_deal(manager, deal.pk, quote.pk, name.split()[0] + " Studio", name)) if convert else (deal, None)

        prepare("Aster Launch Proposal", "202-555-0183", 2400, False)
        deal, project = prepare("Cedar Editorial Launch", "202-555-0184", 3600)
        journey.add_task(manager, deal.pk, "Review editorial schedule", designer.pk, today - timedelta(days=1))
        journey.add_task(manager, deal.pk, "Prepare final layout", designer.pk, today + timedelta(days=3))
        campaign = create_campaign(owner, project.pk, manager.pk, title="Cedar content launch", kind="Content",
                                   objective="Prepare the fictional editorial relaunch", budget=Decimal("500.00"),
                                   starts_on=today, ends_on=today + timedelta(days=20))
        vendor = procurement.vendor(seats["vendor"], company="Cedar Paperworks", email="orders@example.test", category="Print")
        quote = procurement.quote(seats["vendor"], vendor.pk, project.pk, campaign.pk,
                                  description="Campaign proof prints", valid_until=today + timedelta(days=7),
                                  lines=[{"description": "Proof pack", "quantity": 2, "unit_price": Decimal(45)}])
        po = procurement.draft(seats["vendor"], quote.pk, today + timedelta(days=4))
        procurement.issue(finance, po.pk)

        deal, project = prepare("Lotus Brand Approval", "202-555-0185", 2200)
        task = journey.add_task(manager, deal.pk, "Prepare launch proof", designer.pk, today)
        journey.finish_assigned_task(designer, task.pk)
        proof = journey.submit_deliverable(manager, deal.pk, "Lotus primary mark proof")
        share = ProjectShare.objects.create(project=project, published=True, show_quote=True)
        AccessGrant.objects.create(share=share, member=seats["client"])
        share_review(owner, project.pk, proof.pk, None)

        for number, name, paid in ((186, "Willow Unpaid Invoice", 0), (187, "Indigo Partial Invoice", 400)):
            deal, project = prepare(name, f"202-555-0{number}", 1500)
            task = journey.add_task(manager, deal.pk, "Prepare proof", designer.pk, today)
            journey.finish_assigned_task(designer, task.pk)
            proof = journey.submit_deliverable(manager, deal.pk, "Approved client proof")
            journey.record_approval(manager, deal.pk, proof.pk, "Fictional accepted proof")
            invoice = journey.issue_invoice(finance, deal.pk, proof.pk, due_on=today + timedelta(days=5))
            if paid:
                journey.post_payment(finance, deal.pk, Decimal(paid), "operations-lab-partial", invoice.pk)

        rule = save_definition(owner, name="Assign routed inquiries", action="lead.assign", condition={},
                               parameters={"assignee": seats["sales"].pk}, delay_seconds=0)
        set_enabled(owner, rule.pk, True)
        for number, name in ((188, "Rowan Routed Inquiry"), (189, "Elm Expired Routing Example")):
            lead = journey.capture_lead(owner, name, f"202-555-0{number}", today)
            event = OutboxEvent.objects.get(agency=agency, type="lead.created", subject_id=lead.pk)
            receive_event(event)
            execution = Execution.objects.get(event=event, version=rule.version)
            if number == 189:
                # Exercise the native deadline path with a simulated overdue worker clock.
                with patch("apps.flowengine.services.timezone.now", return_value=execution.deadline_at + timedelta(seconds=1)):
                    execute_due(execution.pk)
            else:
                execute_due(execution.pk)
        self.stdout.write("Created Pilot Operations Lab. The original six pilot scenarios were retained.")

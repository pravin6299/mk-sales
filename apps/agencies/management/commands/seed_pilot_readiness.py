import os
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.agencies.models import Agency, Membership
from apps.campaigns.services import create_campaign
from apps.flowengine.services import save_definition, set_enabled
from apps.journey import ledger, recurring, services as journey
from apps.platform_core.models import ModuleEntitlement
from apps.portal.models import AccessGrant, ProjectShare
from apps.portal.services import decide, share_review
from apps.procurement import order_lines, services as procurement


WORKSPACE = "AgencyFlow Pilot Lab"
ACCOUNTS = {
    "owner": ("pilot-owner", "owner"),
    "manager": ("pilot-manager", "manager"),
    "sales": ("pilot-sales", "sales"),
    "designer": ("pilot-designer", "team"),
    "finance": ("pilot-finance", "finance"),
    "vendor": ("pilot-buyer", "team"),
    "client": ("pilot-client", "client"),
}


class Command(BaseCommand):
    help = "Seed fictional pilot readiness scenarios in one dedicated local workspace."

    def add_arguments(self, parser):
        parser.add_argument("--outdoor", action="store_true", help="Include an optional outdoor campaign case.")

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG or not settings.SANDBOX_LEDGER_ENABLED:
            raise CommandError("This fixture requires local debug mode and the sandbox ledger.")
        password = os.environ.get("AGENCYFLOW_PILOT_PASSWORD", "")
        try:
            validate_password(password)
        except ValidationError as error:
            raise CommandError("Set AGENCYFLOW_PILOT_PASSWORD to a strong local demo password.") from error
        if Agency.objects.filter(name=WORKSPACE).exists():
            raise CommandError("The pilot fixture already exists. Use a fresh disposable database to reseed.")
        if get_user_model().objects.filter(username__in=[row[0] for row in ACCOUNTS.values()]).exists():
            raise CommandError("A pilot fixture username is already in use.")
        agency = Agency.objects.create(name=WORKSPACE)
        seats = {}
        for key, (username, role) in ACCOUNTS.items():
            user = get_user_model().objects.create_user(username=username, password=password)
            seats[key] = Membership.objects.create(agency=agency, user=user, role=role)
        seats["vendor"].permissions.add(Permission.objects.get(content_type__app_label="procurement", codename="change_purchaseorder"))
        ModuleEntitlement.objects.bulk_create([
            ModuleEntitlement(agency=agency, module=module, allocated=True, enabled=True)
            for module in ("crm", "delivery", "finance", "procurement", "costing", "portal", "campaigns",
                           "inbox", "automation", "visual_automation")
        ])
        today = timezone.localdate()
        for index, name, kind in (
            (1, "Harbor Social Retainer", "Social media"), (2, "Juniper Brand Design", "Branding"),
            (3, "Bluebird Print Launch", "Print advertising"), (4, "Meadow Search Campaign", "Digital marketing"),
            (5, "Maple Cancellation", "Branding"), (6, "Lighthouse Outdoor Placement", "Outdoor advertising"),
        ):
            if index == 6 and not options["outdoor"]:
                continue
            self.case(seats, today, index, name, kind)
        rule = save_definition(seats["owner"], name="Pilot recurring invoices", action="invoice.recurring.issue",
                               condition={}, parameters={}, delay_seconds=0)
        set_enabled(seats["owner"], rule.pk, True)
        self.stdout.write("Seeded AgencyFlow Pilot Lab. Sign in with a pilot username and the password you supplied.")

    def case(self, seats, today, index, name, kind):
        owner, manager, finance, designer = (seats[key] for key in ("owner", "manager", "finance", "designer"))
        lead = journey.capture_lead(owner, name, f"202-555-01{index:02d}", today)
        deal = journey.open_deal(owner, lead.pk, name)
        quote = journey.quote_deal(owner, deal.pk, f"{kind} pilot quote", Decimal(1000), today + timedelta(days=14))
        project = journey.win_deal(manager, deal.pk, quote.pk, name.split()[0] + " Studio", name)
        task = journey.add_task(manager, deal.pk, "Prepare creative proof", designer.pk, today)
        if index == 4:
            journey.reassign_task(manager, deal.pk, task.pk, manager.pk)
            journey.finish_assigned_task(manager, task.pk)
        else:
            journey.finish_assigned_task(designer, task.pk)
        proof = journey.submit_deliverable(manager, deal.pk, "Creative proof v1")
        if index == 2:
            share = ProjectShare.objects.create(project=project, published=True, show_quote=True, show_billing=True)
            AccessGrant.objects.create(share=share, member=seats["client"])
            review = share_review(owner, project.pk, proof.pk, None)
            decide(seats["client"], share.pk, review.pk, "revision", "Update the brand mark")
            proof = journey.submit_deliverable(manager, deal.pk, "Creative proof v2 with brand mark")
            review = share_review(owner, project.pk, proof.pk, None)
            decide(seats["client"], share.pk, review.pk, "approved", "Approved revision")
        else:
            journey.record_approval(manager, deal.pk, proof.pk, "Fictional pilot approval.")
        invoice = journey.issue_invoice(finance, deal.pk, proof.pk, Decimal(25), Decimal(0),
                                        due_on=today - timedelta(days=3) if index == 3 else today + timedelta(days=14))
        if index == 5:
            ledger.credit(finance, deal.pk, invoice.pk, "cancel-request", "Fictional client cancelled", cancel=True)
        else:
            journey.post_payment(finance, deal.pk, Decimal(400) if index == 3 else invoice.amount, "pilot-payment")
        campaign = create_campaign(owner, project.pk, manager.pk, title=name, kind=kind,
                                   objective="Verify the fictional pilot delivery workflow", budget=Decimal(700),
                                   starts_on=today, ends_on=today + timedelta(days=30))
        if index == 1:
            recurring.configure(finance, deal.pk, Decimal(500), 10, today, None, True)
        if index == 3:
            vendor = procurement.vendor(seats["vendor"], company="Bluebird Press", email="", category="Print")
            proposal = procurement.quote(seats["vendor"], vendor.pk, project.pk, campaign.pk,
                                         description="Printed collateral", valid_until=today + timedelta(days=10), lines=[
                {"description": "Flyers", "quantity": 4, "unit_price": Decimal(15)},
                {"description": "Posters", "quantity": 2, "unit_price": Decimal(30)},
            ])
            order = procurement.draft(seats["vendor"], proposal.pk, today + timedelta(days=2))
            procurement.issue(finance, order.pk)
            flyer = order.lines.get(source__description="Flyers")
            poster = order.lines.get(source__description="Posters")
            receipt = order_lines.receive(seats["vendor"], order.pk, "delivery-one", [
                {"line_id": flyer.pk, "accepted": 2, "damaged": 2, "rejected": 0, "explanation": "Damaged cartons"},
                {"line_id": poster.pk, "accepted": 2, "damaged": 0, "rejected": 0, "explanation": ""},
            ])
            order_lines.review(finance, receipt.pk, "Accepted quantities verified")
            order_lines.change(finance, order.pk, "reduce-flyers", "Leave damaged units with vendor",
                               lines=[{"line_id": flyer.pk, "quantity": 2}])
            bill = order_lines.bill(finance, order.pk, "bill-one", today, [
                {"line_id": flyer.pk, "quantity": 2}, {"line_id": poster.pk, "quantity": 2},
            ])
            procurement.pay(finance, bill.pk, "pilot-vendor-payment", Decimal(30))
        procurement.expense(finance, project.pk, title="Fictional direct costs", amount=Decimal(50), incurred_on=today)
        procurement.rate(finance, designer.pk, Decimal(40))
        procurement.labor(finance, project.pk, designer.pk, "approved-hour", today, 60)
        procurement.plan(finance, project.pk, Decimal(700), confirm=True)

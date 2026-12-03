from datetime import timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone

from apps.agencies.models import Agency, Membership
from apps.crm.services import visible_leads
from apps.finance.services import reserve_number
from apps.flowengine.services import cancel_pending
from apps.platform_core.services import available_modules, record_domain_change, require_access

from .models import Client, Deal, Deliverable, Invoice, Payment, Project, Quotation, Task

SALES = "journey.change_deal"
DELIVERY = "journey.change_project"
FINANCE = "journey.add_invoice"


class StateConflict(Exception):
    pass


class ScopeMissing(Exception):
    pass


def emit(member, event_type, row, version=1, data=None):
    record_domain_change(
        agency_id=member.agency_id, actor_id=member.user_id, event_type=event_type,
        subject_id=row.pk, aggregate_version=version, data=data,
    )


def change_scope(member, module, permission):
    Agency.objects.select_for_update().get(pk=member.agency_id)
    member = Membership.objects.select_related("agency").filter(pk=member.pk, user__is_active=True).first()
    require_access(member, permission, module)
    return member


def visible_deals(member):
    leads = visible_leads(member)
    return Deal.objects.filter(lead__in=leads).select_related("lead")


def target(query, **match):
    row = query.filter(**match).first()
    if row is None:
        raise ScopeMissing
    return row


@transaction.atomic
def open_deal(member, lead_id, title):
    member = change_scope(member, "crm", SALES)
    lead = target(visible_leads(member), pk=lead_id)
    if not lead.follow_up:
        raise StateConflict("Schedule a follow-up before opening a deal.")
    row, created = Deal.objects.get_or_create(lead=lead, defaults={"title": title})
    if created:
        emit(member, "deal.created", row)
    return row


@transaction.atomic
def quote_deal(member, deal_id, description, amount, expires_on):
    member = change_scope(member, "crm", SALES)
    deal = target(visible_deals(member), pk=deal_id)
    if Project.objects.filter(deal=deal).exists() or expires_on < timezone.localdate(timezone=ZoneInfo(member.agency.timezone)):
        raise StateConflict("The deal is closed or the expiry date has passed.")
    latest = deal.quotations.order_by("-number").first()
    if latest and (latest.description, latest.amount, latest.expires_on) == (description, amount, expires_on):
        return latest
    quote = Quotation.objects.create(
        deal=deal, number=latest.number + 1 if latest else 1, description=description,
        amount=amount, currency=member.agency.currency, expires_on=expires_on,
    )
    emit(member, "quotation.issued", quote, data={"expires_on": expires_on.isoformat()})
    return quote


@transaction.atomic
def win_deal(member, deal_id, quote_id, company, project_title):
    member = change_scope(member, "delivery", SALES)
    require_access(member, DELIVERY, "delivery")
    deal = target(visible_deals(member), pk=deal_id)
    existing = Project.objects.filter(deal=deal).select_related("client").first()
    if existing:
        if existing.client.quotation_id != quote_id:
            raise StateConflict("The deal already uses a different quotation.")
        return existing
    quote = target(deal.quotations.all(), pk=quote_id)
    if deal.quotations.filter(number__gt=quote.number).exists() or quote.expires_on < timezone.localdate(timezone=ZoneInfo(member.agency.timezone)):
        raise StateConflict("The selected quotation is superseded or expired.")
    cancel_pending(member.agency_id, "quotation.issued", deal.quotations.values("id"), "deal_won")
    client = Client.objects.create(quotation=quote, company=company, contact_email=deal.lead.email)
    project = Project.objects.create(deal=deal, client=client, title=project_title)
    deal.lead.status = deal.lead.Status.CLOSED
    deal.lead.save(update_fields=["status", "updated_at"])
    emit(member, "deal.won", deal, data={"project_id": str(project.pk)})
    emit(member, "client.created", client)
    emit(member, "project.created", project)
    return project


def project_for(member, deal_id):
    return target(Project.objects.filter(deal__in=visible_deals(member)), deal_id=deal_id)


@transaction.atomic
def add_task(member, deal_id, title, assignee_id, due_on=None):
    member = change_scope(member, "delivery", DELIVERY)
    project = project_for(member, deal_id)
    if project.deliverables.exists():
        raise StateConflict("Review has already started.")
    assignee = target(Membership.objects, pk=assignee_id, agency_id=member.agency_id, active=True, user__is_active=True)
    if assignee.role == Membership.Role.CLIENT:
        raise PermissionDenied
    task, created = Task.objects.get_or_create(project=project, title=title, assignee=assignee, defaults={"due_on": due_on})
    if created:
        emit(member, "task.created", task)
    return task


@transaction.atomic
def finish_task(member, deal_id, task_id):
    member = change_scope(member, "delivery", DELIVERY)
    project = project_for(member, deal_id)
    task = target(project.tasks.all(), pk=task_id)
    return complete_task(member, task)


def complete_task(member, task):
    if not task.completed_at:
        task.completed_at = timezone.now()
        task.save(update_fields=["completed_at"])
        emit(member, "task.completed", task)
    return task


@transaction.atomic
def submit_deliverable(member, deal_id, description):
    member = change_scope(member, "delivery", DELIVERY)
    project = project_for(member, deal_id)
    if not project.tasks.exists() or project.tasks.filter(completed_at__isnull=True).exists():
        raise StateConflict("Complete the assigned tasks before submitting the deliverable.")
    if Invoice.objects.filter(project=project).exists():
        raise StateConflict("The project has already been invoiced.")
    latest = project.deliverables.order_by("-version").first()
    if latest and latest.description == description:
        return latest
    deliverable = Deliverable.objects.create(
        project=project, version=latest.version + 1 if latest else 1, description=description,
    )
    emit(member, "approval.pending", deliverable)
    return deliverable


@transaction.atomic
def record_approval(member, deal_id, deliverable_id, evidence):
    member = change_scope(member, "delivery", DELIVERY)
    project = project_for(member, deal_id)
    deliverable = target(project.deliverables.all(), pk=deliverable_id)
    from apps.portal.models import Review

    if Review.objects.filter(deliverable=deliverable).exists():
        raise StateConflict("This version is shared for a direct client decision.")
    if project.deliverables.filter(version__gt=deliverable.version).exists():
        raise StateConflict("Only the latest deliverable version can be approved.")
    if not deliverable.accepted_at:
        deliverable.accepted_at = timezone.now()
        deliverable.accepted_by_id = member.user_id
        deliverable.evidence = evidence
        deliverable.save(update_fields=["accepted_at", "accepted_by", "evidence"])
        cancel_pending(member.agency_id, "approval.pending", [deliverable.pk], "approval_recorded")
        emit(member, "approval.completed", deliverable)
    return deliverable


def finance_project(member, deal_id):
    return target(Project.objects.filter(deal__lead__agency_id=member.agency_id), deal_id=deal_id)


def ledger_member(member):
    if not settings.SANDBOX_LEDGER_ENABLED:
        raise PermissionDenied("The sandbox ledger is disabled.")
    return change_scope(member, "finance", FINANCE)


@transaction.atomic
def issue_invoice(member, deal_id, deliverable_id, discount=Decimal(0), tax_rate=Decimal(0), rounding="half_up", due_on=None):
    member = ledger_member(member)
    project = finance_project(member, deal_id)
    from .ledger import price

    quote = project.client.quotation
    gross, pricing = price(quote.amount, discount, tax_rate, rounding)
    existing = Invoice.objects.filter(project=project, recurring_on__isnull=True).first()
    if existing:
        if existing.deliverable_id != deliverable_id:
            raise StateConflict("An invoice already exists for another version.")
        if (existing.pricing and existing.pricing != pricing) or (due_on and due_on != existing.due_on):
            raise StateConflict("Use a credit note to adjust an issued invoice.")
        return existing
    deliverable = target(project.deliverables.all(), pk=deliverable_id)
    if not deliverable.accepted_at or project.deliverables.filter(version__gt=deliverable.version).exists():
        raise StateConflict("Approve the latest deliverable before creating an invoice.")
    today = timezone.localdate(timezone=ZoneInfo(member.agency.timezone))
    year = str(today.year)
    due_on = due_on or today + timedelta(days=14)
    number = reserve_number(agency_id=member.agency_id, series="DEMO-INV", period=year)
    invoice = Invoice.objects.create(
        project=project, deliverable=deliverable, number=f"DEMO-INV-{year}-{number:04d}",
        amount=gross, currency=quote.currency, pricing=pricing, due_on=due_on,
    )
    emit(member, "invoice.created", invoice, data={
        "due_on": due_on.isoformat(),
    })
    return invoice


@transaction.atomic
def post_payment(member, deal_id, amount, reference, invoice_id=None):
    member = ledger_member(member)
    project = finance_project(member, deal_id)
    invoices = Invoice.objects.filter(project=project)
    invoice = target(invoices, pk=invoice_id) if invoice_id else target(invoices, recurring_on__isnull=True)
    existing = invoice.payments.filter(reference=reference).first()
    if existing:
        if existing.amount != amount:
            raise StateConflict("The payment reference is already in use.")
        return existing
    from .ledger import totals

    balance = totals(invoice)["balance"]
    if amount > balance:
        raise StateConflict("The payment exceeds the invoice balance.")
    payment = Payment.objects.create(invoice=invoice, reference=reference, amount=amount)
    if amount == balance:
        cancel_pending(member.agency_id, "invoice.created", [invoice.pk], "invoice_paid")
    emit(member, "payment.received", payment, data={"invoice_id": str(invoice.pk)})
    return payment


@transaction.atomic
def set_follow_up(member, lead_id, follow_up):
    from apps.crm.models import Lead
    from apps.crm.services import schedule_follow_up

    member = change_scope(member, "crm", SALES)
    try:
        return schedule_follow_up(member, lead_id, follow_up)
    except Lead.DoesNotExist as error:
        raise ScopeMissing from error


@transaction.atomic
def capture_lead(member, name, phone, follow_up):
    from apps.crm.forms import LeadForm
    from apps.crm.services import save_lead

    member = change_scope(member, "crm", SALES)
    form = LeadForm({
        "name": name, "phone": phone, "source": "manual", "follow_up": follow_up,
    }, membership=member)
    if not form.is_valid():
        raise StateConflict("Enter a valid contact or check for an existing lead.")
    return save_lead(member, form)


@transaction.atomic
def finish_assigned_task(member, task_id):
    Agency.objects.select_for_update().get(pk=member.agency_id)
    member = Membership.objects.filter(pk=member.pk, active=True, user__is_active=True).first()
    if (
        member is None or member.role == Membership.Role.CLIENT
        or "delivery" not in available_modules(member.agency_id)
    ):
        raise PermissionDenied
    task = target(Task.objects, pk=task_id, assignee=member, project__deal__lead__agency_id=member.agency_id)
    return complete_task(member, task)


@transaction.atomic
def create_workflow_task(agency_id, deal_id, title):
    Agency.objects.select_for_update().get(pk=agency_id)
    if "delivery" not in available_modules(agency_id):
        return False
    project = Project.objects.filter(deal_id=deal_id, deal__lead__agency_id=agency_id).select_related(
        "deal__lead",
    ).first()
    if not project or project.deliverables.exists():
        return False
    assignee = Membership.objects.filter(
        pk=project.deal.lead.assignee_id, agency_id=agency_id, active=True, user__is_active=True,
    ).exclude(role=Membership.Role.CLIENT).first()
    if assignee is None:
        assignee = Membership.objects.filter(agency_id=agency_id, role="owner", active=True, user__is_active=True).first()
    if assignee is None:
        return False
    task, created = Task.objects.get_or_create(project=project, title=title, assignee=assignee)
    if created:
        record_domain_change(agency_id=agency_id, actor_id=None, event_type="task.created", subject_id=task.pk,
                             aggregate_version=1, data={"origin": "flowengine"})
    return created


@transaction.atomic
def reassign_task(member, deal_id, task_id, assignee_id):
    from apps.platform_core.models import OutboxEvent

    member = change_scope(member, "delivery", DELIVERY)
    project = project_for(member, deal_id)
    task = target(project.tasks.all(), pk=task_id, completed_at__isnull=True)
    assignee = target(Membership.objects.exclude(role=Membership.Role.CLIENT), pk=assignee_id,
                      agency_id=member.agency_id, active=True, user__is_active=True)
    if task.assignee_id != assignee.pk:
        previous = task.assignee_id
        task.assignee = assignee
        task.save(update_fields=["assignee"])
        count = OutboxEvent.objects.filter(agency_id=member.agency_id, subject_id=task.pk, type="task.reassigned").count()
        emit(member, "task.reassigned", task, version=count + 1, data={"previous": previous, "assignee": assignee.pk})
    return task

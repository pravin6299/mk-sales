from datetime import timedelta
from zoneinfo import ZoneInfo

from celery import shared_task
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_date

from apps.agencies.models import Agency
from apps.finance.services import reserve_number
from apps.flowengine.models import Definition
from apps.flowengine.registry import Action, Trigger, register_action, register_trigger
from apps.flowengine.services import cancel_pending
from apps.platform_core.models import OutboxEvent
from apps.platform_core.services import available_modules, record_domain_change

from .flow_adapter import no_parameters
from .models import BillingSchedule, Invoice
from .services import StateConflict, emit, finance_project, ledger_member

TRIGGER = "invoice.recurring_due"


@transaction.atomic
def configure(member, deal_id, amount, day, begins_on, ends_on, enabled):
    member = ledger_member(member)
    project = finance_project(member, deal_id)
    if not Invoice.objects.filter(project=project, recurring_on__isnull=True).exists():
        raise StateConflict("Issue the initial sandbox invoice before scheduling recurring charges.")
    if ends_on and ends_on < begins_on:
        raise StateConflict("The schedule end cannot precede the start.")
    values = {"amount": amount, "day": day, "begins_on": begins_on, "ends_on": ends_on, "enabled": enabled}
    row, created = BillingSchedule.objects.get_or_create(project=project, defaults=values)
    if not created:
        if all(getattr(row, key) == value for key, value in values.items()):
            return row
        for key, value in values.items():
            setattr(row, key, value)
        row.revision += 1
        row.save(update_fields=[*values, "revision"])
        cancel_pending(member.agency_id, TRIGGER, [row.pk], "billing_schedule_changed")
    emit(member, "billing.schedule.saved", row, version=row.revision)
    return row


@shared_task
def emit_monthly_events():
    if not settings.SANDBOX_LEDGER_ENABLED:
        return
    eligible = Definition.objects.filter(enabled=True, version__trigger=TRIGGER).values("agency_id")
    for schedule in BillingSchedule.objects.filter(enabled=True, project__deal__lead__agency_id__in=eligible).select_related(
        "project__deal__lead__agency",
    ).iterator():
        agency = schedule.project.deal.lead.agency
        if not {"automation", "finance"}.issubset(available_modules(agency.pk)):
            continue
        today = timezone.localdate(timezone=ZoneInfo(agency.timezone))
        due = today.replace(day=schedule.day)
        if not schedule.begins_on <= due <= today or (schedule.ends_on and due > schedule.ends_on):
            continue
        OutboxEvent.objects.get_or_create(
            agency=agency, type=TRIGGER, subject_id=schedule.pk,
            aggregate_version=due.toordinal() * 1000000 + schedule.revision,
            defaults={"data": {"due_on": due.isoformat(), "revision": schedule.revision}},
        )


@transaction.atomic
def issue_recurring(event, parameters):
    if not settings.SANDBOX_LEDGER_ENABLED:
        return False
    agency = Agency.objects.select_for_update().get(pk=event.agency_id)
    if "finance" not in available_modules(agency.pk):
        return False
    schedule = BillingSchedule.objects.filter(
        pk=event.subject_id, enabled=True, revision=event.data.get("revision"), project__deal__lead__agency=agency,
    ).first()
    due = parse_date(event.data.get("due_on", ""))
    today = timezone.localdate(timezone=ZoneInfo(agency.timezone))
    if (not schedule or not due or due.day != schedule.day or not schedule.begins_on <= due <= today
            or (schedule.ends_on and due > schedule.ends_on)):
        return False
    invoices = Invoice.objects.filter(project=schedule.project)
    anchor = invoices.filter(recurring_on__isnull=True).select_related("deliverable").first()
    if not anchor or not anchor.deliverable.accepted_at or invoices.filter(recurring_on=due).exists():
        return False
    year = str(today.year)
    number = reserve_number(agency_id=agency.pk, series="DEMO-INV", period=year)
    invoice = Invoice.objects.create(
        project=schedule.project, deliverable=anchor.deliverable, number=f"DEMO-INV-{year}-{number:04d}",
        amount=schedule.amount, currency=anchor.currency, recurring_on=due, due_on=today + timedelta(days=14),
    )
    from apps.procurement.services import invalidate

    invalidate(schedule.project_id)
    record_domain_change(
        agency_id=agency.pk, actor_id=None, event_type="invoice.created", subject_id=invoice.pk,
        aggregate_version=1, data={"due_on": (today + timedelta(days=14)).isoformat()},
    )
    return True


def register():
    register_trigger(TRIGGER, Trigger(TRIGGER, 1, "finance", {}, label="When a sandbox monthly invoice is due"))
    register_action("invoice.recurring.issue", Action(TRIGGER, "Issue the scheduled sandbox invoice", no_parameters, issue_recurring))

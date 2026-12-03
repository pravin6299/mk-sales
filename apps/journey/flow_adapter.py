from rest_framework import serializers

from apps.agencies.models import Membership
from apps.flowengine.registry import Action, Trigger, register_action, register_trigger
from apps.notifications.services import send_workflow_alert

from .models import Deliverable, Invoice, Project, Quotation


def no_parameters(agency_id, values):
    if values:
        raise serializers.ValidationError({"parameters": "This action has no parameters."})
    return {}


def owners(event, message):
    sent = [
        send_workflow_alert(event, member, message)
        for member in Membership.objects.filter(
            agency_id=event.agency_id, active=True, user__is_active=True, role=Membership.Role.OWNER,
        ).select_related("user")
    ]
    return any(sent)


def quote_reminder(event, parameters):
    quote = Quotation.objects.filter(pk=event.subject_id, deal__lead__agency_id=event.agency_id).first()
    if quote and not Project.objects.filter(deal=quote.deal).exists() and not quote.deal.quotations.filter(number__gt=quote.number).exists():
        return owners(event, "A quotation is due to expire.")
    return False


def approval_reminder(event, parameters):
    deliverable = Deliverable.objects.filter(
        pk=event.subject_id, accepted_at__isnull=True, project__deal__lead__agency_id=event.agency_id,
    ).first()
    if deliverable and not deliverable.project.deliverables.filter(version__gt=deliverable.version).exists():
        return owners(event, "A deliverable is awaiting approval.")
    return False


def invoice_reminder(event, parameters):
    invoice = Invoice.objects.filter(pk=event.subject_id, project__deal__lead__agency_id=event.agency_id).first()
    from .ledger import totals

    if invoice and totals(invoice)["balance"] > 0:
        return owners(event, "A sandbox invoice has an outstanding balance.")
    return False


def register():
    for trigger, module, label, clock, action, action_label, execute in (
        ("quotation.issued", "crm", "When a quotation expires", "expires_on",
         "quote.remind", "Notify owner about quotation expiry", quote_reminder),
        ("approval.pending", "delivery", "When a deliverable enters review", "",
         "approval.remind", "Notify owner about pending approval", approval_reminder),
        ("invoice.created", "finance", "When a sandbox invoice is due", "due_on",
         "invoice.remind", "Notify owner about an unpaid invoice", invoice_reminder),
    ):
        register_trigger(trigger, Trigger(trigger, 1, module, {}, label=label, schedule_field=clock))
        register_action(action, Action(trigger, action_label, no_parameters, execute))

import logging

from django.db import DatabaseError, transaction
from django.utils import timezone

from apps.agencies.models import Membership

from apps.platform_core.services import available_modules

from .models import LeadCreatedEvent, Notification

logger = logging.getLogger(__name__)


@transaction.atomic
def dispatch_event(event_id):
    event = LeadCreatedEvent.objects.select_for_update().get(pk=event_id)
    if event.processed_at:
        return
    recipients = Membership.objects.filter(
        agency_id=event.lead.agency_id, active=True, role=Membership.Role.OWNER,
    )
    if "crm" not in available_modules(event.lead.agency_id):
        recipients = recipients.none()
    Notification.objects.bulk_create([
        Notification(event=event, recipient=recipient) for recipient in recipients
    ])
    event.processed_at = timezone.now()
    event.save(update_fields=["processed_at"])


def dispatch_after_commit(event_id):
    try:
        dispatch_event(event_id)
    except DatabaseError:
        logger.exception("Lead event %s remains pending", event_id)


def inbox(membership):
    if membership is None or not membership.allows("crm.manage_leads"):
        return Notification.objects.none()
    if "crm" not in available_modules(membership.agency_id):
        return Notification.objects.none()
    return Notification.objects.filter(
        recipient=membership, event__lead__agency_id=membership.agency_id,
    ).select_related("event__lead")


def send_workflow_alert(event, recipient, message):
    from .models import WorkflowAlert

    if recipient.agency_id != event.agency_id or not recipient.active or not recipient.user.is_active:
        return False
    _, created = WorkflowAlert.objects.get_or_create(event=event, recipient=recipient, message=message)
    return created


def workflow_inbox(membership):
    from .models import WorkflowAlert

    if membership is None or not membership.active or "automation" not in available_modules(membership.agency_id):
        return WorkflowAlert.objects.none()
    return WorkflowAlert.objects.filter(
        recipient=membership, event__agency_id=membership.agency_id,
    ).order_by("-created_at", "-id")

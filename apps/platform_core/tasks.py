from datetime import timedelta

from celery import shared_task
from django.db import DatabaseError, connection, transaction
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from apps.flowengine.registry import triggers
from apps.flowengine.services import CONSUMER as FLOWENGINE_CONSUMER, receive_event
from apps.notifications.models import LeadCreatedEvent
from apps.notifications.services import dispatch_event

from .models import ConsumerReceipt, OutboxEvent

LEAD_CONSUMER = "notifications.lead_created"


@shared_task(autoretry_for=(DatabaseError,), retry_backoff=True, max_retries=5)
@transaction.atomic
def deliver_lead_created(event_id):
    event = OutboxEvent.objects.select_for_update().get(
        pk=event_id, type="lead.created", schema_version=1,
    )
    receive_event(event)
    if ConsumerReceipt.objects.filter(event=event, consumer=LEAD_CONSUMER).exists():
        return
    existing = LeadCreatedEvent.objects.filter(
        lead_id=event.subject_id, lead__agency_id=event.agency_id,
    ).first()
    if existing:
        dispatch_event(existing.pk)
    ConsumerReceipt.objects.create(event=event, consumer=LEAD_CONSUMER)


@shared_task(autoretry_for=(DatabaseError,), retry_backoff=True, max_retries=5)
@transaction.atomic
def deliver_flow_event(event_id):
    event = OutboxEvent.objects.select_for_update().get(pk=event_id)
    receive_event(event)


@shared_task
def publish_pending():
    stale = timezone.now() - timedelta(minutes=5)
    receipts = ConsumerReceipt.objects.filter(event_id=OuterRef("pk"), consumer=LEAD_CONSUMER)
    flow_receipts = ConsumerReceipt.objects.filter(event_id=OuterRef("pk"), consumer=FLOWENGINE_CONSUMER)
    legacy_events = Q(type="lead.created", schema_version=1)
    registered = Q(pk__in=[])
    for trigger in triggers.values():
        registered |= Q(type=trigger.event_type, schema_version=trigger.schema_version)
    eligible = OutboxEvent.objects.filter(
        Q(published_at__isnull=True) | Q(published_at__lt=stale),
        (legacy_events & ~Exists(receipts)) | (registered & ~Exists(flow_receipts)),
    )
    candidates = list(eligible.order_by("occurred_at", "id").values_list("pk", flat=True)[:50])
    for event_id in candidates:
        with transaction.atomic():
            event = eligible.select_for_update(
                skip_locked=connection.features.has_select_for_update_skip_locked,
            ).filter(pk=event_id).first()
            if event is None:
                continue
            event.published_at = timezone.now()
            event.save(update_fields=["published_at"])
        try:
            task = deliver_lead_created if event.type == "lead.created" and event.schema_version == 1 else deliver_flow_event
            task.apply_async(args=[str(event_id)], retry=False)
        except Exception:
            OutboxEvent.objects.filter(pk=event_id, published_at=event.published_at).update(
                published_at=None,
            )
            raise

from django.core.management.base import BaseCommand

from apps.notifications.models import LeadCreatedEvent
from apps.notifications.services import dispatch_event


class Command(BaseCommand):
    help = "Dispatch up to 100 pending lead events."

    def handle(self, *args, **options):
        pending = LeadCreatedEvent.objects.filter(processed_at__isnull=True).order_by("pk")
        for event_id in list(pending.values_list("pk", flat=True)[:100]):
            dispatch_event(event_id)

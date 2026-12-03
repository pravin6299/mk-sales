from celery import shared_task
from django.db.models import Q
from django.utils import timezone

from .models import Execution
from .schedule import generate_periodic_events  # Register the Beat task through Celery autodiscovery.
from .services import execute_due


@shared_task
def run_due():
    due = Execution.objects.filter(
        Q(status=Execution.Status.PENDING, available_at__lte=timezone.now())
        | Q(status=Execution.Status.WAITING, deadline_at__lte=timezone.now()),
    ).order_by("available_at", "id").values_list("id", flat=True)[:50]
    for execution_id in list(due):
        execute_due(execution_id)

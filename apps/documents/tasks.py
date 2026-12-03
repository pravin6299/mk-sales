import logging

from celery import shared_task
from django.conf import settings

from .models import LeadAttachment
from .services import scan_attachment

logger = logging.getLogger(__name__)


@shared_task
def scan_pending():
    if not settings.PRIVATE_SCAN_EXECUTABLE:
        return
    rows = LeadAttachment.objects.filter(scan_state=LeadAttachment.ScanState.QUARANTINED).order_by("created_at")
    for attachment_id in list(rows.values_list("pk", flat=True)[:20]):
        try:
            scan_attachment(attachment_id)
        except Exception as error:
            logger.warning("Private attachment %s scan remains pending: %s", attachment_id, type(error).__name__)

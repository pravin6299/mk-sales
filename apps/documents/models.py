import uuid

from django.conf import settings
from django.db import models


class LeadAttachment(models.Model):
    class ScanState(models.TextChoices):
        QUARANTINED = "quarantined", "Quarantined"
        CLEAN = "clean", "Clean"
        BLOCKED = "blocked", "Blocked"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    lead = models.ForeignKey("crm.Lead", on_delete=models.PROTECT)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    storage_key = models.CharField(max_length=255, unique=True)
    filename = models.CharField(max_length=160)
    content_type = models.CharField(max_length=40)
    size = models.PositiveIntegerField()
    scan_state = models.CharField(
        max_length=16, choices=ScanState.choices, default=ScanState.QUARANTINED,
    )
    created_at = models.DateTimeField(auto_now_add=True)

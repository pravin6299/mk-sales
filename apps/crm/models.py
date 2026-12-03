import uuid

from django.conf import settings
from django.db import models


class Lead(models.Model):
    class Source(models.TextChoices):
        MANUAL = "manual", "Manual"
        WEBSITE = "website", "Website"
        INSTAGRAM = "instagram", "Instagram"
        FACEBOOK = "facebook", "Facebook"
        WHATSAPP = "whatsapp", "WhatsApp"
        REFERRAL = "referral", "Referral"
        PHONE = "phone", "Phone"
        ADVERTISEMENT = "advertisement", "Advertisement"

    class Status(models.TextChoices):
        NEW = "new", "New"
        CONTACTED = "contacted", "Contacted"
        QUALIFIED = "qualified", "Qualified"
        CLOSED = "closed", "Closed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    agency = models.ForeignKey("agencies.Agency", on_delete=models.CASCADE)
    name = models.CharField(max_length=120)
    phone = models.CharField(max_length=40)
    normalized_phone = models.CharField(max_length=40, editable=False)
    email = models.EmailField(blank=True)
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.MANUAL)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW)
    interested_service = models.CharField(max_length=120, blank=True)
    assignee = models.ForeignKey(
        "agencies.Membership", null=True, blank=True, on_delete=models.SET_NULL,
    )
    follow_up = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    archived = models.BooleanField(default=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "id"]
        permissions = [("manage_leads", "Can manage all workspace leads and assign leads")]
        indexes = [models.Index(fields=["agency", "archived", "status"])]
        constraints = [
            models.UniqueConstraint(fields=["agency", "normalized_phone"], name="unique_lead_phone"),
        ]

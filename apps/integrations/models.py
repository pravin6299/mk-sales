import uuid

from django.db import models


class Connection(models.Model):
    class Provider(models.TextChoices):
        WEBSITE = "website", "Website inquiries"
        LEAD_ADS = "lead_ads", "Meta Lead Ads"
        WHATSAPP = "whatsapp", "Meta WhatsApp Cloud"
        EMAIL = "email", "Email"
        SMS = "sms", "SMS"
        GOOGLE = "google", "Google services"
        PAYMENT = "payment", "Payments"
        WEBHOOK = "webhook", "Webhooks"
        AI = "ai", "AI provider"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    agency = models.ForeignKey("agencies.Agency", on_delete=models.PROTECT)
    service_member = models.ForeignKey("agencies.Membership", on_delete=models.PROTECT)
    provider = models.CharField(max_length=20, choices=Provider.choices)
    sealed_credentials = models.BinaryField()
    enabled = models.BooleanField(default=True)


class Receipt(models.Model):
    connection = models.ForeignKey(Connection, on_delete=models.PROTECT)
    external_id = models.CharField(max_length=80)
    payload_hash = models.CharField(max_length=64)
    status = models.CharField(max_length=24)
    subject_id = models.UUIDField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["connection", "external_id"], name="unique_connector_delivery"),
        ]
        indexes = [models.Index(fields=["connection", "created_at"])]


class Consent(models.Model):
    connection = models.ForeignKey(Connection, on_delete=models.PROTECT)
    subject_id = models.UUIDField()
    purpose = models.CharField(max_length=40)
    granted = models.BooleanField(default=False)
    recorded_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["connection", "subject_id", "purpose"], name="unique_connector_consent"),
        ]


class SandboxDelivery(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    connection = models.ForeignKey(Connection, on_delete=models.PROTECT)
    subject_id = models.UUIDField()
    purpose = models.CharField(max_length=40)
    key = models.CharField(max_length=80)
    sealed_payload = models.BinaryField()
    status = models.CharField(max_length=16, default="pending")
    attempts = models.PositiveIntegerField(default=0)
    available_at = models.DateTimeField()
    provider_id = models.CharField(max_length=120, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["connection", "key"], name="unique_sandbox_delivery_key"),
        ]

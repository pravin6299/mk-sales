import uuid

from django.conf import settings
from django.db import models


class ModuleEntitlement(models.Model):
    agency = models.ForeignKey("agencies.Agency", on_delete=models.CASCADE)
    module = models.CharField(max_length=32)
    allocated = models.BooleanField(default=False)
    enabled = models.BooleanField(default=False)
    revision = models.PositiveBigIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["agency", "module"], name="unique_agency_module"),
        ]


class AuditEntry(models.Model):
    agency = models.ForeignKey("agencies.Agency", on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=80)
    subject_id = models.CharField(max_length=80)
    details = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["agency", "-created_at", "-id"])]


class OutboxEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    agency = models.ForeignKey("agencies.Agency", on_delete=models.PROTECT)
    type = models.CharField(max_length=80)
    schema_version = models.PositiveSmallIntegerField(default=1)
    subject_id = models.UUIDField()
    aggregate_version = models.PositiveBigIntegerField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    correlation_id = models.UUIDField(default=uuid.uuid4)
    occurred_at = models.DateTimeField(auto_now_add=True)
    data = models.JSONField(default=dict)
    published_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["agency", "type", "subject_id", "aggregate_version"],
                name="unique_outbox_subject_version",
            ),
        ]
        indexes = [models.Index(
            fields=["occurred_at", "id"],
            condition=models.Q(published_at__isnull=True),
            name="outbox_unpublished_order",
        )]


class ConsumerReceipt(models.Model):
    event = models.ForeignKey(OutboxEvent, on_delete=models.PROTECT)
    consumer = models.CharField(max_length=80)
    processed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["event", "consumer"], name="unique_event_consumer"),
        ]

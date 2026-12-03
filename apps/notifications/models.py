from django.db import models


class LeadCreatedEvent(models.Model):
    lead = models.OneToOneField("crm.Lead", on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)


class Notification(models.Model):
    event = models.ForeignKey(LeadCreatedEvent, on_delete=models.CASCADE)
    recipient = models.ForeignKey("agencies.Membership", on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.UniqueConstraint(fields=["event", "recipient"], name="unique_event_recipient"),
        ]


class WorkflowAlert(models.Model):
    event = models.ForeignKey("platform_core.OutboxEvent", on_delete=models.PROTECT)
    recipient = models.ForeignKey("agencies.Membership", on_delete=models.PROTECT)
    message = models.CharField(max_length=160)
    read_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["event", "recipient", "message"], name="unique_workflow_alert"),
        ]

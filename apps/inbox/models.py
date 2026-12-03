import uuid

from django.conf import settings
from django.db import models


class Conversation(models.Model):
    class Channel(models.TextChoices):
        WEBSITE = "website", "Website"
        EMAIL = "email", "Email"
        WHATSAPP = "whatsapp", "WhatsApp"
        MANUAL = "manual", "Manual"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    agency = models.ForeignKey("agencies.Agency", on_delete=models.PROTECT)
    channel = models.CharField(max_length=12, choices=Channel.choices)
    title = models.CharField(max_length=120)
    lead = models.ForeignKey("crm.Lead", null=True, on_delete=models.PROTECT)
    project = models.ForeignKey("journey.Project", null=True, on_delete=models.PROTECT)
    assignee = models.ForeignKey("agencies.Membership", null=True, on_delete=models.SET_NULL)
    last_activity = models.DateTimeField(auto_now=True)
    last_inbound = models.DateTimeField(null=True)

    class Meta:
        indexes = [models.Index(fields=["agency", "-last_activity", "id"])]
        permissions = [("manage_conversations", "Can manage all conversations and assignments")]


class ConversationRead(models.Model):
    conversation = models.ForeignKey(Conversation, on_delete=models.PROTECT)
    member = models.ForeignKey("agencies.Membership", on_delete=models.PROTECT)
    read_at = models.DateTimeField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["conversation", "member"], name="unique_inbox_read_member")]


class Message(models.Model):
    class Kind(models.TextChoices):
        INBOUND = "inbound", "Received"
        NOTE = "note", "Internal note"
        OUTBOUND = "outbound", "Reply"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    conversation = models.ForeignKey(Conversation, on_delete=models.PROTECT, related_name="messages")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
    kind = models.CharField(max_length=12, choices=Kind.choices)
    text = models.TextField(max_length=2000)
    intake = models.OneToOneField("integrations.Receipt", null=True, on_delete=models.PROTECT)
    delivery = models.OneToOneField("integrations.SandboxDelivery", null=True, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

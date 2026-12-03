import uuid

from django.db import models


class Definition(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    agency = models.ForeignKey("agencies.Agency", on_delete=models.PROTECT)
    name = models.CharField(max_length=120)
    enabled = models.BooleanField(default=False)
    version = models.ForeignKey("Version", null=True, on_delete=models.PROTECT, related_name="+")
    enabled_at = models.DateTimeField(null=True)


class Version(models.Model):
    definition = models.ForeignKey(Definition, on_delete=models.PROTECT, related_name="versions")
    number = models.PositiveIntegerField()
    trigger = models.CharField(max_length=80)
    condition = models.JSONField(default=dict)
    action = models.CharField(max_length=80)
    parameters = models.JSONField(default=dict)
    delay_seconds = models.PositiveIntegerField(default=0)
    graph = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["definition", "number"], name="unique_flow_version_number"),
        ]


class Execution(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending"
        WAITING = "waiting", "Awaiting approval"
        SUCCEEDED = "succeeded"
        SKIPPED = "skipped"
        CANCELLED = "cancelled"
        DEAD = "dead"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    version = models.ForeignKey(Version, on_delete=models.PROTECT)
    event = models.ForeignKey("platform_core.OutboxEvent", on_delete=models.PROTECT)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    available_at = models.DateTimeField()
    deadline_at = models.DateTimeField()
    attempts = models.PositiveIntegerField(default=0)
    retries = models.PositiveIntegerField(default=0)
    program = models.JSONField(default=list)
    cursor = models.PositiveIntegerField(default=0)
    error = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["version", "event"], name="unique_flow_version_event"),
        ]
        indexes = [models.Index(fields=["status", "available_at", "id"], name="flow_ready_execution")]


class Step(models.Model):
    execution = models.ForeignKey(Execution, on_delete=models.PROTECT, related_name="steps")
    attempt = models.PositiveIntegerField()
    outcome = models.CharField(max_length=16)
    code = models.CharField(max_length=80, blank=True)
    finished_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["execution", "attempt"], name="unique_flow_step_attempt"),
        ]


class GraphDraft(models.Model):
    definition = models.OneToOneField(Definition, on_delete=models.PROTECT)
    graph = models.JSONField()
    updated_at = models.DateTimeField(auto_now=True)


class WorkspacePause(models.Model):
    agency = models.OneToOneField("agencies.Agency", on_delete=models.PROTECT)
    paused_at = models.DateTimeField(null=True)
    resumed_at = models.DateTimeField(null=True)

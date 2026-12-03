import uuid

from django.db import models


class Campaign(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey("journey.Project", on_delete=models.PROTECT)
    title = models.CharField(max_length=120)
    kind = models.CharField(max_length=80)
    objective = models.TextField(max_length=1000)
    budget = models.DecimalField(max_digits=16, decimal_places=2)
    currency = models.CharField(max_length=3)
    starts_on = models.DateField()
    ends_on = models.DateField()
    manager = models.ForeignKey("agencies.Membership", on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(budget__gte=0), name="campaign_budget_nonnegative"),
            models.CheckConstraint(condition=models.Q(ends_on__gte=models.F("starts_on")), name="campaign_dates_ordered"),
        ]


class CreativeAsset(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    campaign = models.ForeignKey(Campaign, on_delete=models.PROTECT, related_name="assets")
    title = models.CharField(max_length=120)
    tags = models.JSONField(default=list)


class AssetVersion(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    asset = models.ForeignKey(CreativeAsset, on_delete=models.PROTECT, related_name="versions")
    number = models.PositiveIntegerField()
    file = models.ForeignKey("documents.LeadAttachment", on_delete=models.PROTECT)
    revision_note = models.CharField(max_length=240, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["asset", "number"], name="unique_creative_asset_version")]


class ContentItem(models.Model):
    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        REVIEW = "review", "In review"
        APPROVED = "approved", "Approved"
        PUBLISHED = "published", "Published"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    campaign = models.ForeignKey(Campaign, on_delete=models.PROTECT, related_name="content")
    title = models.CharField(max_length=120)
    channel = models.CharField(max_length=60)
    deadline = models.DateTimeField()
    assignee = models.ForeignKey("agencies.Membership", on_delete=models.PROTECT)
    asset_version = models.ForeignKey(AssetVersion, null=True, on_delete=models.PROTECT)
    client_deliverable = models.ForeignKey("journey.Deliverable", null=True, on_delete=models.PROTECT)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PLANNED)
    published_at = models.DateTimeField(null=True)


class Observation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    campaign = models.ForeignKey(Campaign, on_delete=models.PROTECT, related_name="observations")
    metric = models.CharField(max_length=60)
    observed_on = models.DateField()
    value = models.DecimalField(max_digits=16, decimal_places=2)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["campaign", "metric", "observed_on"], name="unique_campaign_metric_day")]

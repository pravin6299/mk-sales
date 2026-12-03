import uuid

from django.conf import settings
from django.db import models


class ProjectShare(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.OneToOneField("journey.Project", on_delete=models.PROTECT)
    published = models.BooleanField(default=False)
    show_quote = models.BooleanField(default=False)
    show_billing = models.BooleanField(default=False)


class InvitationScope(models.Model):
    invitation = models.OneToOneField("agencies.Invitation", on_delete=models.PROTECT)
    share = models.ForeignKey(ProjectShare, on_delete=models.PROTECT)


class AccessGrant(models.Model):
    share = models.ForeignKey(ProjectShare, on_delete=models.PROTECT)
    member = models.ForeignKey("agencies.Membership", on_delete=models.PROTECT)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["share", "member"], name="unique_portal_project_access")]


class Milestone(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    share = models.ForeignKey(ProjectShare, on_delete=models.PROTECT)
    title = models.CharField(max_length=120)
    due_on = models.DateField()
    completed = models.BooleanField(default=False)


class Contract(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    share = models.ForeignKey(ProjectShare, on_delete=models.PROTECT)
    title = models.CharField(max_length=120)
    summary = models.TextField(max_length=2000)
    renewal_on = models.DateField(null=True)
    shared_at = models.DateTimeField(auto_now_add=True)


class Review(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    share = models.ForeignKey(ProjectShare, on_delete=models.PROTECT)
    deliverable = models.OneToOneField("journey.Deliverable", on_delete=models.PROTECT)
    attachment = models.ForeignKey("documents.LeadAttachment", null=True, on_delete=models.PROTECT)
    shared_at = models.DateTimeField(auto_now_add=True)


class Decision(models.Model):
    class Choice(models.TextChoices):
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        REVISION = "revision", "Revision requested"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    review = models.OneToOneField(Review, on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    choice = models.CharField(max_length=12, choices=Choice.choices)
    comment = models.TextField(max_length=1000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class Comment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    review = models.ForeignKey(Review, on_delete=models.PROTECT, related_name="messages")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    text = models.CharField(max_length=1000)
    from_client = models.BooleanField()
    created_at = models.DateTimeField(auto_now_add=True)


class ClientNotice(models.Model):
    share = models.ForeignKey(ProjectShare, on_delete=models.PROTECT)
    member = models.ForeignKey("agencies.Membership", on_delete=models.PROTECT)
    review = models.ForeignKey(Review, on_delete=models.PROTECT)
    read_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["member", "review"], name="unique_portal_review_notice")]

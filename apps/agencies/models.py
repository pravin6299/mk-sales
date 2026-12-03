import uuid

from django.conf import settings
from django.db import models


class Agency(models.Model):
    class Lifecycle(models.TextChoices):
        ACTIVE = "active", "Active"
        SUSPENDED = "suspended", "Suspended"
        CLOSED = "closed", "Closed"

    class Subscription(models.TextChoices):
        TRIAL = "trial", "Trial"
        ACTIVE = "active", "Active"
        PAST_DUE = "past_due", "Past due"
        ENDED = "ended", "Ended"

    lifecycle = models.CharField(max_length=12, choices=Lifecycle.choices, default=Lifecycle.ACTIVE)
    subscription_status = models.CharField(max_length=12, choices=Subscription.choices, default=Subscription.ACTIVE)
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    allocation_id = models.UUIDField(null=True, unique=True, editable=False)
    allocation_revision = models.PositiveBigIntegerField(default=0)
    name = models.CharField(max_length=120)
    timezone = models.CharField(max_length=64, default="Asia/Kolkata")
    currency = models.CharField(max_length=3, default="INR")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Membership(models.Model):
    class Role(models.TextChoices):
        OWNER = "owner", "Agency owner"
        ADMIN = "admin", "Agency admin"
        MANAGER = "manager", "Manager"
        SALES = "sales", "Sales executive"
        TEAM = "team", "Team member"
        FINANCE = "finance", "Finance staff"
        CLIENT = "client", "Client user"

    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    role = models.CharField(max_length=20, choices=Role.choices)
    active = models.BooleanField(default=True)
    permissions = models.ManyToManyField("auth.Permission", blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["agency", "user"], name="unique_agency_user"),
        ]

    def allows(self, permission):
        if not self.active or self.role == self.Role.CLIENT:
            return False
        if self.role in {self.Role.OWNER, self.Role.ADMIN}:
            return True
        app, codename = permission.split(".", 1)
        if self.permissions.filter(content_type__app_label=app, codename=codename).exists():
            return True
        return permission in {
            self.Role.MANAGER: {
                "crm.view_lead", "crm.add_lead", "crm.change_lead", "crm.manage_leads",
                "journey.change_deal", "journey.change_project",
            },
            self.Role.SALES: {"crm.view_lead", "crm.add_lead", "crm.change_lead", "journey.change_deal"},
            self.Role.FINANCE: {"journey.add_invoice", "procurement.change_purchaseorder",
                                "procurement.add_vendorbill", "procurement.change_projectcostplan"},
        }.get(self.role, set())


class Invitation(models.Model):
    agency = models.ForeignKey(Agency, on_delete=models.CASCADE)
    email = models.EmailField()
    role = models.CharField(max_length=20, choices=Membership.Role.choices)
    digest = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    redeemed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT,
    )
    redeemed_at = models.DateTimeField(null=True)
    revoked_at = models.DateTimeField(null=True)

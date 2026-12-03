import uuid

from django.conf import settings
from django.db import models


class Deal(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    lead = models.OneToOneField("crm.Lead", on_delete=models.PROTECT)
    title = models.CharField(max_length=120)
    created_at = models.DateTimeField(auto_now_add=True)


class Quotation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    deal = models.ForeignKey(Deal, on_delete=models.PROTECT, related_name="quotations")
    number = models.PositiveIntegerField()
    description = models.CharField(max_length=240)
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    currency = models.CharField(max_length=3)
    expires_on = models.DateField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["deal", "number"], name="unique_deal_quote_version"),
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="positive_quote_amount"),
        ]


class Client(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    quotation = models.OneToOneField(Quotation, on_delete=models.PROTECT)
    company = models.CharField(max_length=120)
    contact_email = models.EmailField(blank=True)


class Project(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    deal = models.OneToOneField(Deal, on_delete=models.PROTECT)
    client = models.ForeignKey(Client, on_delete=models.PROTECT)
    title = models.CharField(max_length=120)


class Task(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(Project, on_delete=models.PROTECT, related_name="tasks")
    title = models.CharField(max_length=120)
    assignee = models.ForeignKey("agencies.Membership", on_delete=models.PROTECT)
    due_on = models.DateField(null=True)
    completed_at = models.DateTimeField(null=True)


class Deliverable(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(Project, on_delete=models.PROTECT, related_name="deliverables")
    version = models.PositiveIntegerField()
    description = models.CharField(max_length=240)
    accepted_at = models.DateTimeField(null=True)
    accepted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
    evidence = models.CharField(max_length=240, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["project", "version"], name="unique_project_deliverable_version"),
        ]


class Invoice(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    deliverable = models.ForeignKey(Deliverable, on_delete=models.PROTECT)
    project = models.ForeignKey(Project, related_name="invoices", on_delete=models.PROTECT)
    recurring_on = models.DateField(null=True)
    due_on = models.DateField(null=True)
    pricing = models.JSONField(default=dict)
    number = models.CharField(max_length=72)
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    currency = models.CharField(max_length=3)
    issued_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="positive_sandbox_invoice"),
            models.UniqueConstraint(fields=["project"], condition=models.Q(recurring_on__isnull=True),
                                    name="unique_initial_project_invoice"),
            models.UniqueConstraint(fields=["project", "recurring_on"], condition=models.Q(recurring_on__isnull=False),
                                    name="unique_monthly_project_invoice"),
        ]


class Payment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="payments")
    reference = models.CharField(max_length=80)
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["invoice", "reference"], name="unique_sandbox_payment_reference"),
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="positive_sandbox_payment"),
        ]


class BillingSchedule(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.OneToOneField(Project, on_delete=models.PROTECT)
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    day = models.PositiveSmallIntegerField()
    begins_on = models.DateField()
    ends_on = models.DateField(null=True)
    enabled = models.BooleanField(default=True)
    revision = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(day__gte=1, day__lte=28, amount__gt=0), name="valid_sandbox_billing_schedule"),
        ]


class CreditNote(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    invoice = models.ForeignKey(Invoice, related_name="credits", on_delete=models.PROTECT)
    number = models.CharField(max_length=72)
    reference = models.CharField(max_length=80)
    reason = models.CharField(max_length=240)
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    tax = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    cancellation = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["invoice", "reference"], name="unique_sandbox_credit_reference"),
            models.CheckConstraint(condition=models.Q(amount__gt=0, tax__gte=0, tax__lte=models.F("amount")),
                                   name="valid_sandbox_credit_amount"),
        ]


class Refund(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="refunds")
    reference = models.CharField(max_length=80)
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    reason = models.CharField(max_length=240)
    requester = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    approver = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+", null=True)
    requested_at = models.DateTimeField(auto_now_add=True)
    approved_at = models.DateTimeField(null=True)
    rejected_at = models.DateTimeField(null=True)
    rejection_reason = models.CharField(max_length=240, blank=True)
    rejected_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+", null=True)
    reconcile_credit = models.BooleanField(default=False)
    credit_note = models.OneToOneField(CreditNote, on_delete=models.PROTECT, null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["payment", "reference"], name="unique_sandbox_refund_reference"),
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="positive_sandbox_refund"),
            models.CheckConstraint(
                condition=models.Q(approver__isnull=True, approved_at__isnull=True, credit_note__isnull=True)
                | (models.Q(approver__isnull=False, approved_at__isnull=False)
                   & ~models.Q(approver=models.F("requester"))
                   & (models.Q(reconcile_credit=True, credit_note__isnull=False)
                      | models.Q(reconcile_credit=False, credit_note__isnull=True))),
                name="valid_independent_refund_approval",
            ),
            models.CheckConstraint(
                condition=models.Q(rejected_at__isnull=True, rejected_by__isnull=True, rejection_reason="")
                | (models.Q(rejected_at__isnull=False, rejected_by__isnull=False, approved_at__isnull=True)
                   & ~models.Q(rejected_by=models.F("requester"))
                   & ~models.Q(rejection_reason="")),
                name="valid_independent_refund_rejection",
            ),
        ]

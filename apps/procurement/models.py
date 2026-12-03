import uuid

from django.db import models


class Vendor(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    agency = models.ForeignKey("agencies.Agency", on_delete=models.PROTECT)
    company = models.CharField(max_length=120)
    email = models.EmailField(blank=True)
    category = models.CharField(max_length=80)


class VendorQuote(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    vendor = models.ForeignKey(Vendor, on_delete=models.PROTECT)
    project = models.ForeignKey("journey.Project", on_delete=models.PROTECT)
    campaign = models.ForeignKey("campaigns.Campaign", null=True, on_delete=models.PROTECT)
    description = models.CharField(max_length=160)
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=14, decimal_places=2)
    valid_until = models.DateField()


class PurchaseOrder(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    quote = models.OneToOneField(VendorQuote, on_delete=models.PROTECT)
    delivery_due = models.DateField()
    status = models.CharField(max_length=12, default="draft")
    issued_at = models.DateTimeField(null=True)


class Receipt(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order = models.ForeignKey(PurchaseOrder, on_delete=models.PROTECT, related_name="receipts")
    reference = models.CharField(max_length=80)
    quantity = models.PositiveIntegerField()
    recorded_by = models.ForeignKey("agencies.Membership", null=True, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["order", "reference"], name="unique_vendor_receipt_ref"),
        ]


class VendorBill(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order = models.ForeignKey(PurchaseOrder, on_delete=models.PROTECT, related_name="bills")
    reference = models.CharField(max_length=80)
    quantity = models.PositiveIntegerField()
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    due_on = models.DateField()
    posted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["order", "reference"], name="unique_vendor_bill_ref"),
            models.CheckConstraint(condition=models.Q(quantity__gt=0, amount__gt=0), name="positive_vendor_bill"),
        ]


class VendorPayment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    bill = models.ForeignKey(VendorBill, on_delete=models.PROTECT, related_name="payments")
    reference = models.CharField(max_length=80)
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    paid_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["bill", "reference"], name="unique_vendor_payment_ref"),
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="positive_vendor_payment"),
        ]


class ProjectCostPlan(models.Model):
    project = models.OneToOneField("journey.Project", on_delete=models.PROTECT)
    budget = models.DecimalField(max_digits=16, decimal_places=2)
    confirmed_at = models.DateTimeField(null=True)


class DirectCost(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey("journey.Project", on_delete=models.PROTECT)
    title = models.CharField(max_length=120)
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    incurred_on = models.DateField()

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(amount__gt=0), name="positive_project_direct_cost")]


class InternalRate(models.Model):
    member = models.ForeignKey("agencies.Membership", on_delete=models.PROTECT)
    currency = models.CharField(max_length=3)
    per_hour = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["member", "currency"], name="unique_member_currency_rate")]


class LaborCost(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey("journey.Project", on_delete=models.PROTECT)
    member = models.ForeignKey("agencies.Membership", on_delete=models.PROTECT)
    reference = models.CharField(max_length=80)
    worked_on = models.DateField()
    minutes = models.PositiveIntegerField()
    hourly_rate = models.DecimalField(max_digits=12, decimal_places=2)
    amount = models.DecimalField(max_digits=16, decimal_places=2)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["project", "member", "reference"], name="unique_project_labor_ref"),
            models.CheckConstraint(condition=models.Q(minutes__gt=0, amount__gte=0), name="valid_project_labor_cost"),
        ]


class QuoteLine(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    quote = models.ForeignKey(VendorQuote, related_name="lines", on_delete=models.PROTECT)
    description = models.CharField(max_length=160)
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(quantity__gt=0, unit_price__gt=0), name="positive_vendor_quote_line"),
        ]


class OrderLine(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order = models.ForeignKey(PurchaseOrder, related_name="lines", on_delete=models.PROTECT)
    source = models.ForeignKey(QuoteLine, on_delete=models.PROTECT)
    ordered = models.PositiveIntegerField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["order", "source"], name="unique_po_source_line")]


class ReceiptLine(models.Model):
    receipt = models.ForeignKey(Receipt, related_name="lines", on_delete=models.PROTECT)
    line = models.ForeignKey(OrderLine, related_name="receipts", on_delete=models.PROTECT)
    accepted = models.PositiveIntegerField()
    damaged = models.PositiveIntegerField()
    rejected = models.PositiveIntegerField()
    explanation = models.CharField(max_length=240, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["receipt", "line"], name="unique_receipt_order_line"),
            models.CheckConstraint(condition=models.Q(accepted__gt=0) | models.Q(damaged__gt=0) | models.Q(rejected__gt=0),
                                   name="receipt_line_has_quantity"),
        ]


class DiscrepancyReview(models.Model):
    receipt = models.OneToOneField(Receipt, related_name="exception_review", on_delete=models.PROTECT)
    reviewer = models.ForeignKey("agencies.Membership", on_delete=models.PROTECT)
    reason = models.CharField(max_length=240)
    reviewed_at = models.DateTimeField(auto_now_add=True)


class BillLine(models.Model):
    bill = models.ForeignKey(VendorBill, related_name="lines", on_delete=models.PROTECT)
    line = models.ForeignKey(OrderLine, related_name="bill_lines", on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["bill", "line"], name="unique_bill_order_line"),
            models.CheckConstraint(condition=models.Q(quantity__gt=0), name="positive_vendor_bill_line"),
        ]


class OrderChange(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order = models.ForeignKey(PurchaseOrder, related_name="changes", on_delete=models.PROTECT)
    reference = models.CharField(max_length=80)
    reason = models.CharField(max_length=240)
    details = models.JSONField()
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["order", "reference"], name="unique_po_change_reference")]

from decimal import Decimal, ROUND_HALF_UP
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.agencies.models import Agency, Membership
from apps.campaigns.models import Campaign
from apps.flowengine.services import cancel_pending
from apps.journey.models import Invoice, Project
from apps.platform_core.models import AuditEntry
from apps.platform_core.services import record_domain_change, require_access

from .models import DirectCost, InternalRate, LaborCost, ProjectCostPlan, PurchaseOrder, QuoteLine, OrderLine, Receipt, Vendor, VendorBill, VendorPayment, VendorQuote

MANAGE = "procurement.change_purchaseorder"
POST = "procurement.add_vendorbill"
COST = "procurement.change_projectcostplan"
MAX_AMOUNT = Decimal("99999999999999.99")


class Conflict(Exception):
    pass


def lock(member, permission=MANAGE, module="procurement"):
    Agency.objects.select_for_update().get(pk=member.agency_id)
    member = get_object_or_404(Membership, pk=member.pk, active=True, user__is_active=True)
    require_access(member, permission, module)
    if not settings.SANDBOX_LEDGER_ENABLED:
        raise PermissionDenied("The procurement sandbox is disabled.")
    return member


def total(query, field):
    return query.aggregate(value=Sum(field, default=0))["value"]


def project_for(member, project_id):
    return get_object_or_404(Project.objects.select_related("client__quotation"), pk=project_id,
                             deal__lead__agency_id=member.agency_id)


def orders(member):
    return PurchaseOrder.objects.filter(
        quote__vendor__agency_id=member.agency_id, quote__project__deal__lead__agency_id=member.agency_id,
    )


def audit(member, action, row):
    AuditEntry.objects.create(agency_id=member.agency_id, actor_id=member.user_id, action=action, subject_id=str(row.pk))


def emit(member, action, row, **data):
    record_domain_change(
        agency_id=member.agency_id, actor_id=member.user_id, event_type=action,
        subject_id=row.pk, aggregate_version=1, data=data,
    )


def invalidate(project_id):
    ProjectCostPlan.objects.filter(project_id=project_id, confirmed_at__isnull=False).update(confirmed_at=None)


@transaction.atomic
def vendor(member, **fields):
    member = lock(member)
    row = Vendor.objects.create(agency_id=member.agency_id, **fields)
    audit(member, "vendor.created", row)
    return row


@transaction.atomic
def quote(member, vendor_id, project_id, campaign_id, lines=None, **fields):
    member = lock(member)
    supplier = get_object_or_404(Vendor, agency_id=member.agency_id, pk=vendor_id)
    project = project_for(member, project_id)
    campaign = get_object_or_404(Campaign, pk=campaign_id, project=project) if campaign_id else None
    if lines:
        if sum(line["quantity"] * line["unit_price"] for line in lines) > MAX_AMOUNT:
            raise Conflict("The quotation total exceeds the supported amount.")
        fields["quantity"] = sum(line["quantity"] for line in lines)
        fields["unit_price"] = lines[0]["unit_price"]
    elif fields["unit_price"] * fields["quantity"] > MAX_AMOUNT:
        raise Conflict("The quotation total exceeds the supported amount.")
    row = VendorQuote.objects.create(vendor=supplier, project=project, campaign=campaign, **fields)
    if lines:
        QuoteLine.objects.bulk_create([QuoteLine(quote=row, **line) for line in lines])
    audit(member, "vendor.quote.created", row)
    return row


@transaction.atomic
def draft(member, quote_id, delivery_due):
    member = lock(member)
    proposal = get_object_or_404(VendorQuote, pk=quote_id, vendor__agency_id=member.agency_id,
                                 project__deal__lead__agency_id=member.agency_id)
    row, created = PurchaseOrder.objects.get_or_create(quote=proposal, defaults={"delivery_due": delivery_due})
    if not created and row.delivery_due != delivery_due:
        raise Conflict("This quotation already has an order with another delivery date.")
    if created:
        OrderLine.objects.bulk_create([
            OrderLine(order=row, source=line, ordered=line.quantity) for line in proposal.lines.all()
        ])
        audit(member, "purchase_order.drafted", row)
    return row


@transaction.atomic
def issue(member, order_id):
    member = lock(member, POST)
    row = get_object_or_404(orders(member).select_related("quote"), pk=order_id)
    if row.status == "issued":
        return row
    if row.status != "draft":
        raise Conflict("Only a draft purchase order can be issued.")
    today = timezone.localdate(timezone=ZoneInfo(member.agency.timezone))
    if row.quote.valid_until < today or row.delivery_due < today:
        raise Conflict("The quotation or planned delivery has expired.")
    row.status, row.issued_at = "issued", timezone.now()
    row.save(update_fields=["status", "issued_at"])
    invalidate(row.quote.project_id)
    emit(member, "purchase_order.issued", row, due_on=row.delivery_due.isoformat())
    return row


@transaction.atomic
def receive(member, order_id, reference, quantity):
    member = lock(member)
    order = get_object_or_404(orders(member).select_related("quote"), pk=order_id, status="issued")
    if order.lines.exists():
        raise Conflict("Record receipt quantities by order line.")
    existing = order.receipts.filter(reference=reference).first()
    if existing:
        if existing.quantity != quantity:
            raise Conflict("This receipt reference has another quantity.")
        return existing
    updated = total(order.receipts, "quantity") + quantity
    if updated > order.quote.quantity:
        raise Conflict("Receipt exceeds the ordered quantity.")
    row = Receipt.objects.create(order=order, reference=reference, quantity=quantity)
    emit(member, "purchase_order.received", row)
    if updated == order.quote.quantity:
        cancel_pending(member.agency_id, "purchase_order.issued", [order.pk], "vendor_order_received")
    return row


@transaction.atomic
def bill(member, order_id, reference, quantity, due_on):
    member = lock(member, POST)
    order = get_object_or_404(orders(member).select_related("quote"), pk=order_id, status="issued")
    if order.lines.exists():
        raise Conflict("Post bill quantities by order line.")
    existing = order.bills.filter(reference=reference).first()
    if existing:
        if (existing.quantity, existing.due_on) != (quantity, due_on):
            raise Conflict("This vendor bill reference is already in use.")
        return existing
    if total(order.bills, "quantity") + quantity > total(order.receipts, "quantity"):
        raise Conflict("Only received quantities can be billed.")
    row = VendorBill.objects.create(order=order, reference=reference, quantity=quantity,
                                    amount=quantity * order.quote.unit_price, due_on=due_on)
    invalidate(order.quote.project_id)
    emit(member, "vendor_bill.posted", row, due_on=due_on.isoformat())
    return row


@transaction.atomic
def pay(member, bill_id, reference, amount):
    member = lock(member, POST)
    row = get_object_or_404(VendorBill, pk=bill_id, order__in=orders(member))
    existing = row.payments.filter(reference=reference).first()
    if existing:
        if existing.amount != amount:
            raise Conflict("This vendor payment reference is already in use.")
        return existing
    paid = total(row.payments, "amount")
    if paid + amount > row.amount:
        raise Conflict("Vendor payment exceeds the remaining balance.")
    payment = VendorPayment.objects.create(bill=row, reference=reference, amount=amount)
    emit(member, "vendor_payment.posted", payment)
    if paid + amount == row.amount:
        cancel_pending(member.agency_id, "vendor_bill.posted", [row.pk], "vendor_bill_paid")
    return payment


@transaction.atomic
def plan(member, project_id, budget, confirm=False):
    member = lock(member, COST, "costing")
    project = project_for(member, project_id)
    if confirm:
        has_unmatched = any(
            total(order.bills, "quantity") < (total(order.lines, "ordered") if order.lines.exists() else order.quote.quantity)
            for order in orders(member).filter(quote__project=project, status="issued").select_related("quote")
        )
        if has_unmatched:
            raise Conflict("Finish matching the issued vendor orders before confirming actual costs.")
    row, _ = ProjectCostPlan.objects.update_or_create(project=project, defaults={
        "budget": budget, "confirmed_at": timezone.now() if confirm else None,
    })
    audit(member, "cost_plan.confirmed" if confirm else "cost_plan.saved", row)
    return row


@transaction.atomic
def expense(member, project_id, **fields):
    member = lock(member, COST, "costing")
    project = project_for(member, project_id)
    row = DirectCost.objects.create(project=project, **fields)
    invalidate(project.pk)
    emit(member, "expense.created", row)
    return row


@transaction.atomic
def rate(member, member_id, per_hour):
    member = lock(member, COST, "costing")
    employee = get_object_or_404(Membership.objects.exclude(role=Membership.Role.CLIENT),
                                 agency_id=member.agency_id, active=True, pk=member_id)
    row, _ = InternalRate.objects.update_or_create(member=employee, currency=member.agency.currency,
                                                   defaults={"per_hour": per_hour})
    audit(member, "internal_rate.saved", row)
    return row


@transaction.atomic
def labor(member, project_id, member_id, reference, worked_on, minutes):
    member = lock(member, COST, "costing")
    project = project_for(member, project_id)
    employee = get_object_or_404(Membership.objects.exclude(role=Membership.Role.CLIENT),
                                 agency_id=member.agency_id, pk=member_id)
    existing = LaborCost.objects.filter(project=project, member=employee, reference=reference).first()
    if existing:
        if (existing.worked_on, existing.minutes) != (worked_on, minutes):
            raise Conflict("This time reference is already in use.")
        return existing
    price = get_object_or_404(InternalRate, member=employee, currency=project.client.quotation.currency)
    amount = (price.per_hour * minutes / 60).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    row = LaborCost.objects.create(project=project, member=employee, reference=reference,
                                   worked_on=worked_on, minutes=minutes, hourly_rate=price.per_hour, amount=amount)
    invalidate(project.pk)
    emit(member, "labor.approved", row)
    return row


def snapshot(member, project):
    quote = project.client.quotation
    invoices = Invoice.objects.filter(project=project, currency=quote.currency)
    from apps.journey.ledger import totals

    ledger = [totals(row) for row in invoices]
    invoiced = sum((row["adjusted"] for row in ledger), Decimal(0))
    net_revenue = sum((row["net_revenue"] for row in ledger), Decimal(0))
    collected = sum((row["paid"] for row in ledger), Decimal(0))
    bills = VendorBill.objects.filter(order__quote__project=project, order__quote__vendor__agency_id=member.agency_id)
    vendor_costs = total(bills, "amount")
    vendor_paid = total(VendorPayment.objects.filter(bill__in=bills), "amount")
    direct = total(DirectCost.objects.filter(project=project), "amount")
    payroll = total(LaborCost.objects.filter(project=project), "amount")
    actual = vendor_costs + direct + payroll
    plan = ProjectCostPlan.objects.filter(project=project).first()
    profit = net_revenue - actual if plan and plan.confirmed_at and net_revenue else None
    return {
        "currency": quote.currency, "quoted": str(quote.amount), "invoiced": str(invoiced),
        "collected": str(collected), "net_revenue": str(net_revenue), "vendor_cost": str(vendor_costs), "vendor_paid": str(vendor_paid),
        "direct_cost": str(direct), "labor_cost": str(payroll), "actual_cost": str(actual),
        "budget": str(plan.budget) if plan else None, "completed_cost_review": bool(plan and plan.confirmed_at),
        "receivable": str(invoiced - collected), "payable": str(vendor_costs - vendor_paid),
        "profit": str(profit) if profit is not None else None,
        "margin": str((profit * 100 / net_revenue).quantize(Decimal(".01"))) if profit is not None and invoiced else None,
    }

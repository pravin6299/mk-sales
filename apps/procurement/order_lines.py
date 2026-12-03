from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404

from apps.flowengine.services import cancel_pending

from . import services as svc
from .models import BillLine, DiscrepancyReview, OrderChange, Receipt, ReceiptLine, VendorBill


def resolve(order, rows):
    indexed = {item.pk: item for item in order.lines.select_related("source")}
    if len({row["line_id"] for row in rows}) != len(rows) or any(row["line_id"] not in indexed for row in rows):
        raise svc.Conflict("Use each line once and choose lines from this order.")
    return [(indexed[row["line_id"]], {key: val for key, val in row.items() if key != "line_id"}) for row in rows]


def expected_receipts(order):
    return svc.total(order.lines, "ordered")


@transaction.atomic
def receive(member, order_id, reference, lines):
    member = svc.lock(member)
    order = get_object_or_404(svc.orders(member), pk=order_id, status="issued")
    items = resolve(order, lines)
    proposed = {item.pk: details for item, details in items}
    if existing := order.receipts.filter(reference=reference).first():
        old = {row["line_id"]: {key: value for key, value in row.items() if key != "line_id"}
               for row in existing.lines.values("line_id", "accepted", "damaged", "rejected", "explanation")}
        if proposed != old:
            raise svc.Conflict("This receipt reference already has different quantities.")
        return existing
    for item, details in items:
        if svc.total(item.receipts, "accepted") + details["accepted"] > item.ordered:
            raise svc.Conflict("Accepted units cannot exceed the ordered quantity. Record excess units as rejected.")
    receipt = Receipt.objects.create(order=order, recorded_by=member, reference=reference,
                                     quantity=sum(details["accepted"] for _, details in items))
    ReceiptLine.objects.bulk_create([ReceiptLine(receipt=receipt, line=item, **details) for item, details in items])
    svc.emit(member, "purchase_order.received", receipt)
    if svc.total(order.receipts, "quantity") >= expected_receipts(order):
        cancel_pending(member.agency_id, "purchase_order.issued", [order.pk], "vendor_order_received")
    return receipt


@transaction.atomic
def review(member, receipt_id, reason):
    member = svc.lock(member, svc.POST)
    receipt = get_object_or_404(Receipt, pk=receipt_id, order__in=svc.orders(member))
    if not receipt.lines.filter(Q(damaged__gt=0) | Q(rejected__gt=0)).exists():
        raise svc.Conflict("This receipt has no recorded discrepancy.")
    if receipt.recorded_by_id == member.pk:
        raise svc.Conflict("A different authorized member must review this discrepancy.")
    approval, created = DiscrepancyReview.objects.get_or_create(
        receipt=receipt, defaults={"reviewer": member, "reason": reason},
    )
    if not created and (approval.reviewer_id, approval.reason) != (member.pk, reason):
        raise svc.Conflict("This discrepancy has already been reviewed.")
    if created:
        svc.audit(member, "purchase_order.discrepancy_reviewed", receipt)
    return receipt


@transaction.atomic
def bill(member, order_id, reference, due_on, lines):
    member = svc.lock(member, svc.POST)
    order = get_object_or_404(svc.orders(member), pk=order_id, status="issued")
    items = resolve(order, lines)
    proposed = {item.pk: values["quantity"] for item, values in items}
    if existing := order.bills.filter(reference=reference).first():
        if existing.due_on != due_on or dict(existing.lines.values_list("line_id", "quantity")) != proposed:
            raise svc.Conflict("This reference has different bill terms.")
        return existing
    for item, data in items:
        uncleared = ReceiptLine.objects.filter(
            receipt__order=order, receipt__exception_review__isnull=True,
        ).filter(Q(damaged__gt=0) | Q(rejected__gt=0)).values("receipt_id")
        cleared = item.receipts.exclude(receipt_id__in=uncleared)
        if svc.total(item.bill_lines, "quantity") + data["quantity"] > svc.total(cleared, "accepted"):
            raise svc.Conflict("Bill only accepted units from cleared receipts.")
    amount = sum(item.source.unit_price * proposed[item.pk] for item, _ in items)
    row = VendorBill.objects.create(order=order, reference=reference, amount=amount,
                                    quantity=sum(proposed.values()), due_on=due_on)
    BillLine.objects.bulk_create([BillLine(bill=row, line=item, quantity=proposed[item.pk]) for item, _ in items])
    svc.invalidate(order.quote.project_id)
    svc.emit(member, "vendor_bill.posted", row, due_on=due_on.isoformat())
    return row


@transaction.atomic
def change(member, order_id, reference, reason, lines=None, cancel=False):
    member = svc.lock(member, svc.POST)
    order = get_object_or_404(svc.orders(member), pk=order_id)
    items = resolve(order, lines or [])
    request = {"cancel": cancel, "lines": {str(item.pk): values["quantity"] for item, values in items}}
    if previous := order.changes.filter(reference=reference).first():
        if previous.details["request"] != request or previous.reason != reason:
            raise svc.Conflict("This change reference has different instructions.")
        return previous
    if order.status not in {"draft", "issued"}:
        raise svc.Conflict("This order is closed.")
    before = {str(item.pk): item.ordered for item, _ in items}
    if cancel:
        if order.receipts.filter(quantity__gt=0).exists() or order.bills.exists():
            raise svc.Conflict("Accepted units must remain accounted for. Amend outstanding quantities instead.")
        order.status = "cancelled"
        order.save(update_fields=["status"])
    else:
        if not items:
            raise svc.Conflict("Choose at least one order line to amend.")
        for item, values in items:
            quantity = values["quantity"]
            if quantity < svc.total(item.receipts, "accepted") or quantity > item.source.quantity:
                raise svc.Conflict("Amended quantities must cover accepted units and stay within the signed quote.")
            item.ordered = quantity
        for item, _ in items:
            item.save(update_fields=["ordered"])
    row = OrderChange.objects.create(order=order, reference=reference, reason=reason,
                                     details={"request": request, "previous": before})
    if cancel or svc.total(order.receipts, "quantity") >= expected_receipts(order):
        cancel_pending(member.agency_id, "purchase_order.issued", [order.pk], "vendor_order_changed")
    svc.invalidate(order.quote.project_id)
    svc.emit(member, "purchase_order.cancelled" if cancel else "purchase_order.amended", row)
    return row

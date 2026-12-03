from decimal import Decimal, ROUND_HALF_EVEN, ROUND_HALF_UP
from zoneinfo import ZoneInfo

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.finance.services import reserve_number
from apps.flowengine.services import cancel_pending

from . import services as flow
from .models import BillingSchedule, CreditNote, Invoice, Refund

ROUNDING = {"half_up": ROUND_HALF_UP, "half_even": ROUND_HALF_EVEN}
CENT = Decimal(".01")


def price(subtotal, discount, tax_rate, rounding):
    if not 0 <= discount < subtotal or not 0 <= tax_rate <= 100 or rounding not in ROUNDING:
        raise flow.StateConflict("Use a discount smaller than the quote, a valid tax rate and rounding policy.")
    subtotal = subtotal.quantize(CENT)
    discount = discount.quantize(CENT)
    tax_rate = tax_rate.quantize(CENT)
    net = subtotal - discount
    tax = (net * tax_rate / 100).quantize(CENT, rounding=ROUNDING[rounding])
    gross = net + tax
    if gross > Decimal("99999999999999.99"):
        raise flow.StateConflict("The invoice exceeds the supported amount.")
    return gross, {"subtotal": str(subtotal), "discount": str(discount), "tax_rate": str(tax_rate),
                   "tax": str(tax), "rounding": rounding}


def totals(invoice, *, prefetched=False):
    if prefetched:
        credits = {key: sum(getattr(note, key) for note in invoice.credits.all()) for key in ("amount", "tax")}
        payments = list(invoice.payments.all())
        paid = sum(payment.amount for payment in payments)
        refunded = sum(refund.amount for payment in payments for refund in payment.refunds.all() if refund.approved_at)
    else:
        credits = invoice.credits.aggregate(amount=Sum("amount", default=0), tax=Sum("tax", default=0))
        paid = invoice.payments.aggregate(amount=Sum("amount", default=0))["amount"]
        refunded = Refund.objects.filter(payment__invoice=invoice, approved_at__isnull=False).aggregate(
            total=Sum("amount", default=0))["total"]
    paid -= refunded
    tax = Decimal(invoice.pricing.get("tax", "0")) - credits["tax"]
    adjusted = invoice.amount - credits["amount"]
    return {"face": invoice.amount, "adjusted": adjusted, "paid": paid, "refunded": refunded, "credited": credits["amount"],
            "tax": tax, "net_revenue": adjusted - tax, "balance": adjusted - paid}


@transaction.atomic
def credit(member, deal_id, invoice_id, reference, reason, amount=None, cancel=False, *, pending_refund=Decimal(0)):
    if reference.startswith("refund:") and not pending_refund:
        raise flow.StateConflict("This reference prefix is reserved for refund reconciliation.")
    member = flow.ledger_member(member)
    project = flow.finance_project(member, deal_id)
    invoice = flow.target(Invoice.objects, project=project, pk=invoice_id)
    if existing := invoice.credits.filter(reference=reference).first():
        if (existing.reason != reason or existing.cancellation != cancel or
                (amount is not None and existing.amount != amount)):
            raise flow.StateConflict("This credit reference is already used.")
        return existing
    state = totals(invoice)
    if cancel:
        if state["paid"]:
            raise flow.StateConflict("An invoice with a recorded payment cannot be cancelled in this sandbox.")
        amount = state["balance"]
    if amount is None or not 0 < amount <= state["balance"] + pending_refund:
        raise flow.StateConflict("Credit may only reduce the outstanding balance.")
    rounding = ROUNDING[invoice.pricing.get("rounding", "half_up")]
    tax = min(amount, state["tax"], (state["tax"] * amount / state["adjusted"]).quantize(CENT, rounding=rounding))
    year = str(timezone.localdate(timezone=ZoneInfo(member.agency.timezone)).year)
    sequence = reserve_number(agency_id=member.agency_id, series="DEMO-CN", period=year)
    note = CreditNote.objects.create(invoice=invoice, number=f"DEMO-CN-{year}-{sequence:04d}",
                                     reference=reference, reason=reason, amount=amount, tax=tax, cancellation=cancel)
    if cancel and invoice.recurring_on is None:
        schedule = BillingSchedule.objects.filter(project=project, enabled=True).first()
        if schedule:
            schedule.enabled = False
            schedule.revision += 1
            schedule.save(update_fields=["enabled", "revision"])
            cancel_pending(member.agency_id, "invoice.recurring_due", [schedule.pk], "initial_invoice_cancelled")
    if amount == state["balance"]:
        cancel_pending(member.agency_id, "invoice.created", [invoice.pk], "invoice_settled_by_credit")
    flow.emit(member, "invoice.cancelled" if cancel else "invoice.credited", note,
              data={"invoice_id": str(invoice.pk)})
    return note

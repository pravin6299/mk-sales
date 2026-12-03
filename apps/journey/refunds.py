from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.flowengine.services import cancel_pending

from . import ledger, services as flow
from .models import Payment, Refund


@transaction.atomic
def request_refund(member, deal_id, payment_id, amount, reason, reference, reconcile_credit=False):
    member = flow.ledger_member(member)
    project = flow.finance_project(member, deal_id)
    payment = flow.target(Payment.objects, invoice__project=project, pk=payment_id)
    existing = payment.refunds.filter(reference=reference).first()
    if existing:
        if (existing.amount, existing.reason, existing.reconcile_credit) != (amount, reason, reconcile_credit):
            raise flow.StateConflict("This refund reference is already used.")
        return existing
    reserved = payment.refunds.filter(rejected_at__isnull=True).aggregate(total=Sum("amount", default=0))["total"]
    if not 0 < amount <= payment.amount - reserved:
        raise flow.StateConflict("The refund exceeds the available amount on this payment.")
    refund = payment.refunds.create(amount=amount, reason=reason, reference=reference,
                                    requester=member.user, reconcile_credit=reconcile_credit)
    flow.emit(member, "refund.requested", refund, data={"payment_id": str(payment.pk), "invoice_id": str(payment.invoice_id)})
    return refund


@transaction.atomic
def approve_refund(member, deal_id, refund_id):
    member = flow.ledger_member(member)
    project = flow.finance_project(member, deal_id)
    refund = flow.target(Refund.objects.select_related("payment"), payment__invoice__project=project, pk=refund_id)
    if refund.requester_id == member.user_id:
        raise flow.StateConflict("A different finance approver must review this refund.")
    if refund.rejected_at:
        raise flow.StateConflict("This refund request was rejected.")
    if refund.approved_at:
        return refund
    invoice_id = refund.payment.invoice_id
    note = None
    if refund.reconcile_credit:
        note = ledger.credit(member, deal_id, invoice_id, f"refund:{refund.pk}", refund.reason,
                             refund.amount, pending_refund=refund.amount)
    refund.approver = member.user
    refund.approved_at = timezone.now()
    refund.credit_note = note
    refund.save(update_fields=["approver", "approved_at", "credit_note"])
    cancel_pending(member.agency_id, "invoice.created", [invoice_id], "refund_adjusted_invoice")
    flow.emit(member, "refund.approved", refund, version=2,
              data={"payment_id": str(refund.payment_id), "invoice_id": str(invoice_id)})
    return refund


@transaction.atomic
def reject_refund(member, deal_id, refund_id, reason):
    member = flow.ledger_member(member)
    project = flow.finance_project(member, deal_id)
    refund = flow.target(Refund.objects.select_related("payment"), payment__invoice__project=project, pk=refund_id)
    if refund.requester_id == member.user_id:
        raise flow.StateConflict("A different finance approver must review this refund.")
    if refund.approved_at:
        raise flow.StateConflict("This refund was already approved.")
    if refund.rejected_at:
        if refund.rejection_reason != reason:
            raise flow.StateConflict("This refund request already has a rejection reason.")
        return refund
    refund.rejected_at = timezone.now()
    refund.rejected_by = member.user
    refund.rejection_reason = reason
    refund.save(update_fields=["rejected_at", "rejected_by", "rejection_reason"])
    flow.emit(member, "refund.rejected", refund, version=2,
              data={"payment_id": str(refund.payment_id), "invoice_id": str(refund.payment.invoice_id)})
    return refund

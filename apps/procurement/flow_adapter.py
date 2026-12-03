from django.db.models import Sum

from apps.flowengine.registry import Action, Trigger, register_action, register_trigger
from apps.journey.flow_adapter import no_parameters, owners

from .models import PurchaseOrder, VendorBill


def alert_delivery(event, parameters):
    order = PurchaseOrder.objects.filter(
        pk=event.subject_id, quote__vendor__agency_id=event.agency_id,
        quote__project__deal__lead__agency_id=event.agency_id, status="issued",
    ).select_related("quote").first()
    if order and order.receipts.aggregate(count=Sum("quantity", default=0))["count"] < (order.lines.aggregate(count=Sum("ordered", default=0))["count"] if order.lines.exists() else order.quote.quantity):
        return owners(event, "An open vendor delivery is due.")
    return False


def alert_bill(event, parameters):
    bill = VendorBill.objects.filter(
        pk=event.subject_id, order__quote__vendor__agency_id=event.agency_id,
        order__quote__project__deal__lead__agency_id=event.agency_id,
    ).first()
    if bill and bill.payments.aggregate(amount=Sum("amount", default=0))["amount"] < bill.amount:
        return owners(event, "A sandbox vendor bill is due.")
    return False


def register():
    for key, label, handler in (
        ("purchase_order.issued", "Remind owner about an open vendor delivery", alert_delivery),
        ("vendor_bill.posted", "Remind owner about an unpaid vendor bill", alert_bill),
    ):
        register_trigger(key, Trigger(key, 1, "procurement", {}, label=label, schedule_field="due_on"))
        register_action(f"{key}.notify", Action(key, label, no_parameters, handler))

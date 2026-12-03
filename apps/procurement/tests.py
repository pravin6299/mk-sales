from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.agencies.models import Agency, Membership
from apps.journey.models import Deliverable, Invoice, Payment
from apps.platform_core.models import ModuleEntitlement
from apps.portal.tests import project_fixture

from . import services as svc


@override_settings(SANDBOX_LEDGER_ENABLED=True)
class ProcurementTests(TestCase):
    def test_partial_vendor_payment_and_provisional_margin(self):
        agency = Agency.objects.create(name="Procurement pilot")
        owner = get_user_model().objects.create_user("procurement-owner")
        member = Membership.objects.create(user=owner, agency=agency, role="owner")
        for module in ("crm", "delivery", "finance", "procurement", "costing"):
            ModuleEntitlement.objects.create(agency=agency, module=module, enabled=True, allocated=True)
        project = project_fixture(agency)
        proof = Deliverable.objects.create(project=project, description="proof", version=1)
        invoice = Invoice.objects.create(project=project, deliverable=proof, amount=Decimal(125), currency="INR", number="FIXTURE")
        Payment.objects.create(invoice=invoice, reference="client-p1", amount=Decimal(20))
        due = timezone.localdate() + timedelta(days=5)
        vendor = svc.vendor(member, company="Print supplier", email="", category="Print")
        quote = svc.quote(member, vendor.pk, project.pk, None, description="Printed items", quantity=5,
                          unit_price=Decimal(6), valid_until=due)
        order = svc.draft(member, quote.pk, due)
        svc.issue(member, order.pk)
        svc.receive(member, order.pk, "first", 3)
        with self.assertRaises(svc.Conflict):
            svc.bill(member, order.pk, "oversize", 4, due)
        with self.assertRaises(svc.Conflict):
            svc.plan(member, project.pk, Decimal(80), confirm=True)
        svc.receive(member, order.pk, "second", 2)
        bill = svc.bill(member, order.pk, "valid", 5, due)
        first = svc.pay(member, bill.pk, "paid", Decimal(10))
        self.assertEqual(first.pk, svc.pay(member, bill.pk, "paid", Decimal(10)).pk)
        with self.assertRaises(svc.Conflict):
            svc.pay(member, bill.pk, "overpaid", Decimal(21))
        svc.expense(member, project.pk, title="Mock courier", amount=Decimal(5), incurred_on=due)
        svc.rate(member, member.pk, Decimal(20))
        svc.labor(member, project.pk, member.pk, "hour-1", due, 60)
        tentative = svc.snapshot(member, project)
        self.assertIsNone(tentative["profit"])
        self.assertEqual(Decimal(tentative["receivable"]), Decimal(105))
        self.assertEqual(Decimal(tentative["payable"]), Decimal(20))
        svc.plan(member, project.pk, Decimal(80), confirm=True)
        confirmed = svc.snapshot(member, project)
        self.assertEqual(Decimal(confirmed["actual_cost"]), Decimal(55))
        self.assertEqual(Decimal(confirmed["profit"]), Decimal(70))
        self.assertEqual(confirmed["margin"], "56.00")
        svc.expense(member, project.pk, title="New direct cost", amount=Decimal(3), incurred_on=due)
        self.assertIsNone(svc.snapshot(member, project)["profit"])

    def test_multiple_lines_and_independent_discrepancy_review(self):
        from . import order_lines

        agency = Agency.objects.create(name="Buying agency")
        user = get_user_model().objects.create_user("buyer")
        checker = get_user_model().objects.create_user("controller")
        buyer = Membership.objects.create(agency=agency, user=user, role="owner")
        reviewer = Membership.objects.create(agency=agency, user=checker, role="admin")
        for module in ("crm", "delivery", "finance", "procurement", "costing"):
            ModuleEntitlement.objects.create(agency=agency, module=module, enabled=True, allocated=True)
        project = project_fixture(agency)
        vendor = svc.vendor(buyer, company="Print works", email="", category="Press")
        due = timezone.localdate() + timedelta(days=5)
        quote = svc.quote(buyer, vendor.pk, project.pk, None, valid_until=due, description="Materials", lines=[
            {"description":"Brochures", "quantity": 4, "unit_price":Decimal("20.00")},
            {"description":"Posters", "quantity": 3, "unit_price":Decimal("30.00")},
        ])
        order = svc.draft(buyer, quote.pk, due)
        svc.issue(reviewer, order.pk)
        brochure = order.lines.get(source__description="Brochures")
        poster = order.lines.get(source__description="Posters")
        lines = [{"line_id": brochure.pk, "accepted": 2, "damaged": 1, "rejected": 1, "explanation": "Wet packaging"},
                 {"line_id": poster.pk, "accepted": 3, "damaged": 0, "rejected": 0, "explanation": ""}]
        receipt = order_lines.receive(buyer, order.pk, "delivery-1", lines)
        self.assertEqual(receipt.pk, order_lines.receive(buyer, order.pk, "delivery-1", lines).pk)
        with self.assertRaises(svc.Conflict):
            order_lines.review(buyer, receipt.pk, "Inspected")
        with self.assertRaises(svc.Conflict):
            order_lines.bill(reviewer, order.pk, "bill-1", due, [{"line_id": poster.pk, "quantity": 3}])
        order_lines.review(reviewer, receipt.pk, "Accepted units verified")
        bill = order_lines.bill(reviewer, order.pk, "bill-1", due, [
            {"line_id": poster.pk, "quantity": 3}, {"line_id": brochure.pk, "quantity": 2},
        ])
        self.assertEqual(bill.amount, Decimal("130.00"))
        with self.assertRaises(svc.Conflict):
            order_lines.bill(reviewer, order.pk, "over", due, [{"line_id": brochure.pk, "quantity": 1}])
        with self.assertRaises(svc.Conflict):
            order_lines.change(reviewer, order.pk, "cancel", "Cancel", cancel=True)
        order_lines.change(reviewer, order.pk, "reduce", "Cancel outstanding units",
                           lines=[{"line_id": brochure.pk, "quantity": 2}])
        svc.pay(reviewer, bill.pk, "partial", Decimal(50))
        self.assertEqual(Decimal(svc.snapshot(buyer, project)["payable"]), Decimal(80))

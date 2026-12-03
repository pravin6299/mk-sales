from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import connection, connections
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from apps.agencies.models import Agency, Membership
from apps.platform_core.models import ModuleEntitlement
from apps.portal.tests import project_fixture

from .ledger import credit, price, totals
from .models import Deliverable, Invoice, Payment
from .services import StateConflict, issue_invoice, post_payment


def fixture():
    agency = Agency.objects.create(name="Ledger case")
    member = Membership.objects.create(agency=agency, user=get_user_model().objects.create_user("ledger-case"), role="owner")
    for key in ("crm", "delivery", "finance"):
        ModuleEntitlement.objects.create(agency=agency, module=key, enabled=True, allocated=True)
    project = project_fixture(agency)
    proof = Deliverable.objects.create(project=project, description="Client proof", version=1, accepted_by=member.user, accepted_at=timezone.now())
    return member, project, proof


@override_settings(SANDBOX_LEDGER_ENABLED=True)
class CreditTests(TestCase):
    def test_pricing_credit_and_cancel_are_immutable(self):
        member, project, proof = fixture()
        self.assertEqual(price(Decimal("5"), Decimal(0), Decimal(".1"), "half_even")[0], Decimal("5.00"))
        self.assertEqual(price(Decimal("5"), Decimal(0), Decimal(".1"), "half_up")[0], Decimal("5.01"))
        invoice = issue_invoice(member, project.deal_id, proof.pk, Decimal(5), Decimal(10))
        self.assertEqual(invoice.amount, Decimal(132))
        self.assertEqual(Decimal(invoice.pricing["tax"]), Decimal(12))
        note = credit(member, project.deal_id, invoice.pk, "CN1", "Reduced scope", Decimal(22))
        self.assertEqual(credit(member, project.deal_id, invoice.pk, "CN1", "Reduced scope", Decimal(22)).pk, note.pk)
        self.assertEqual(totals(invoice)["balance"], Decimal(110))
        self.assertEqual(totals(invoice)["net_revenue"], Decimal(100))
        self.assertEqual(credit(member, project.deal_id, invoice.pk, "CN2", "Customer cancelled", cancel=True).amount, Decimal(110))
        self.assertEqual(totals(invoice)["balance"], Decimal(0))
        self.assertEqual(Invoice.objects.get(pk=invoice.pk).amount, Decimal(132))
        with self.assertRaises(StateConflict):
            post_payment(member, project.deal_id, Decimal(1), "late")


@override_settings(SANDBOX_LEDGER_ENABLED=True)
class ConcurrentFinanceTests(TransactionTestCase):
    def test_parallel_payment_and_credit_never_overallocate(self):
        if connection.vendor != "postgresql":
            self.skipTest("PostgreSQL row locking required")
        member, project, proof = fixture()
        invoice = issue_invoice(member, project.deal_id, proof.pk)
        def mutate(kind):
            try:
                if kind == "payment":
                    post_payment(member, project.deal_id, Decimal(80), "P1")
                else:
                    credit(member, project.deal_id, invoice.pk, "C1", "Reduced scope", Decimal(80))
                return True
            except StateConflict:
                return False
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sum(pool.map(mutate, ("payment", "credit"))), 1)
        self.assertEqual(totals(invoice)["balance"], Decimal(45))
        self.assertEqual(invoice.credits.count() + Payment.objects.count(), 1)


    def test_parallel_refund_requests_cannot_overreserve_a_payment(self):
        if connection.vendor != "postgresql":
            self.skipTest("PostgreSQL row locking required")
        from .refunds import request_refund

        member, project, proof = fixture()
        issue_invoice(member, project.deal_id, proof.pk)
        payment = post_payment(member, project.deal_id, Decimal(125), "original")

        def reserve(reference):
            try:
                request_refund(member, project.deal_id, payment.pk, Decimal(90), "Sandbox correction", reference)
                return True
            except StateConflict:
                return False
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sum(pool.map(reserve, ("refund-1", "refund-2"))), 1)
        self.assertEqual(payment.refunds.count(), 1)


@override_settings(SANDBOX_LEDGER_ENABLED=True)
class RefundTests(TestCase):
    def test_refund_requires_independent_finance_and_reconciles_immutable_documents(self):
        from .refunds import approve_refund, reject_refund, request_refund

        member, project, proof = fixture()
        reviewer = Membership.objects.create(agency=member.agency, role="finance",
                                             user=get_user_model().objects.create_user("refund-reviewer"))
        invoice = issue_invoice(member, project.deal_id, proof.pk)
        payment = post_payment(member, project.deal_id, Decimal(125), "refund-payment")
        refund = request_refund(member, project.deal_id, payment.pk, Decimal(30), "Reduced scope", "R1", True)
        self.assertEqual(totals(invoice)["paid"], Decimal(125))
        with self.assertRaises(StateConflict):
            approve_refund(member, project.deal_id, refund.pk)
        with self.assertRaises(StateConflict):
            request_refund(member, project.deal_id, payment.pk, Decimal(96), "Over amount", "R2")
        self.assertEqual(request_refund(member, project.deal_id, payment.pk, Decimal(30), "Reduced scope", "R1", True).pk, refund.pk)
        applied = approve_refund(reviewer, project.deal_id, refund.pk)
        self.assertEqual(approve_refund(reviewer, project.deal_id, refund.pk).credit_note_id, applied.credit_note_id)
        self.assertEqual(totals(invoice)["balance"], Decimal(0))
        self.assertEqual(totals(invoice)["paid"], Decimal(95))
        self.assertEqual(totals(invoice)["net_revenue"], Decimal(95))
        denied = request_refund(member, project.deal_id, payment.pk, Decimal(95), "Mistaken request", "R2")
        with self.assertRaises(StateConflict):
            reject_refund(member, project.deal_id, denied.pk, "Already resolved")
        rejected = reject_refund(reviewer, project.deal_id, denied.pk, "Already resolved")
        self.assertEqual(reject_refund(reviewer, project.deal_id, denied.pk, "Already resolved").pk, rejected.pk)
        with self.assertRaises(StateConflict):
            approve_refund(reviewer, project.deal_id, denied.pk)
        self.assertEqual(totals(invoice)["paid"], Decimal(95))
        remainder = request_refund(member, project.deal_id, payment.pk, Decimal(95), "Correct receipt", "R3")
        approve_refund(reviewer, project.deal_id, remainder.pk)
        self.assertEqual(totals(invoice)["balance"], Decimal(95))
        self.assertEqual(totals(invoice)["paid"], Decimal(0))
        self.assertEqual(invoice.credits.count(), 1)
        payment.refresh_from_db()
        self.assertEqual(payment.amount, Decimal(125))

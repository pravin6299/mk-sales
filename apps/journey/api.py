from decimal import Decimal

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.agencies.models import Membership
from apps.crm.services import visible_leads
from apps.platform_core.services import available_modules, require_access

from . import ledger as money, recurring, refunds, services as flow
from .models import BillingSchedule, Invoice, Project, Task


class CaptureInput(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    phone = serializers.CharField(max_length=40)
    follow_up = serializers.DateField()


class FollowUpInput(serializers.Serializer):
    lead_id = serializers.UUIDField()
    follow_up = serializers.DateField()


class DealInput(serializers.Serializer):
    lead_id = serializers.UUIDField()
    title = serializers.CharField(max_length=120)


class DealCommand(serializers.Serializer):
    deal_id = serializers.UUIDField()


class QuoteInput(DealCommand):
    description = serializers.CharField(max_length=240)
    amount = serializers.DecimalField(max_digits=16, decimal_places=2, min_value=Decimal(".01"))
    expires_on = serializers.DateField()


class WinInput(DealCommand):
    quote_id = serializers.UUIDField()
    company = serializers.CharField(max_length=120)
    project_title = serializers.CharField(max_length=120)


class TaskInput(DealCommand):
    due_on = serializers.DateField(allow_null=True, default=None)
    title = serializers.CharField(max_length=120)
    assignee_id = serializers.IntegerField(min_value=1)


class CompleteInput(DealCommand):
    task_id = serializers.UUIDField()


class SubmitInput(DealCommand):
    description = serializers.CharField(max_length=240)


class ReviewInput(DealCommand):
    deliverable_id = serializers.UUIDField()
    evidence = serializers.CharField(max_length=240)


class InvoiceInput(DealCommand):
    deliverable_id = serializers.UUIDField()
    discount = serializers.DecimalField(max_digits=16, decimal_places=2, default=Decimal(0), min_value=Decimal(0))
    tax_rate = serializers.DecimalField(max_digits=5, decimal_places=2, default=Decimal(0), min_value=Decimal(0), max_value=Decimal(100))
    rounding = serializers.ChoiceField(tuple(money.ROUNDING), default="half_up")
    due_on = serializers.DateField(required=False)


class CreditInput(DealCommand):
    invoice_id = serializers.UUIDField()
    reference = serializers.CharField(max_length=80)
    reason = serializers.CharField(max_length=240)
    cancel = serializers.BooleanField(default=False)
    amount = serializers.DecimalField(max_digits=16, decimal_places=2, required=False, min_value=Decimal(".01"))


class ReassignInput(CompleteInput):
    assignee_id = serializers.IntegerField(min_value=1)


class PaymentInput(DealCommand):
    invoice_id = serializers.UUIDField(required=False)
    amount = serializers.DecimalField(max_digits=16, decimal_places=2, min_value=Decimal(".01"))
    reference = serializers.CharField(max_length=80)


class RefundInput(DealCommand):
    payment_id = serializers.UUIDField()
    reference = serializers.CharField(max_length=80)
    reason = serializers.CharField(max_length=240)
    amount = serializers.DecimalField(max_digits=16, decimal_places=2, min_value=Decimal(".01"))
    reconcile_credit = serializers.BooleanField(default=False)


class RefundApprovalInput(DealCommand):
    refund_id = serializers.UUIDField()


class RefundRejectionInput(RefundApprovalInput):
    reason = serializers.CharField(max_length=240)


class ScheduleInput(DealCommand):
    amount = serializers.DecimalField(max_digits=16, decimal_places=2, min_value=Decimal(".01"))
    day = serializers.IntegerField(min_value=1, max_value=28)
    begins_on = serializers.DateField()
    ends_on = serializers.DateField(allow_null=True, default=None)
    enabled = serializers.BooleanField(default=True)


COMMANDS = {
    "refund": (RefundInput, refunds.request_refund),
    "approve-refund": (RefundApprovalInput, refunds.approve_refund),
    "reject-refund": (RefundRejectionInput, refunds.reject_refund),
    "credit": (CreditInput, money.credit), "reassign": (ReassignInput, flow.reassign_task),
    "billing-schedule": (ScheduleInput, recurring.configure),
    "capture": (CaptureInput, flow.capture_lead), "follow-up": (FollowUpInput, flow.set_follow_up),
    "open": (DealInput, flow.open_deal), "quote": (QuoteInput, flow.quote_deal),
    "win": (WinInput, flow.win_deal), "task": (TaskInput, flow.add_task),
    "complete": (CompleteInput, flow.finish_task), "submit": (SubmitInput, flow.submit_deliverable),
    "approve": (ReviewInput, flow.record_approval), "invoice": (InvoiceInput, flow.issue_invoice),
    "payment": (PaymentInput, flow.post_payment),
}


def member_for(request, workspace_id):
    member = get_object_or_404(Membership, agency_id=workspace_id, user=request.user, active=True)
    require_access(member, flow.SALES, "crm")
    return member


class JourneyCommandView(APIView):
    def post(self, request, workspace_id, command):
        if command in {"billing-schedule", "invoice", "payment", "credit", "refund", "approve-refund", "reject-refund"}:
            member = get_object_or_404(Membership, agency_id=workspace_id, user=request.user, active=True)
            require_access(member, flow.FINANCE, "finance")
        else:
            member = member_for(request, workspace_id)
        if command not in COMMANDS:
            return Response(status=404)
        schema, handler = COMMANDS[command]
        serializer = schema(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            result = handler(member, **serializer.validated_data)
        except flow.ScopeMissing:
            return Response(status=404)
        except flow.StateConflict as error:
            return Response({"detail": str(error)}, status=409)
        return Response({"id": result.pk})


class JourneyView(APIView):
    def get(self, request, workspace_id):
        member = member_for(request, workspace_id)
        modules = available_modules(workspace_id)
        delivery = "delivery" in modules and member.allows(flow.DELIVERY)
        ledger = settings.SANDBOX_LEDGER_ENABLED and "finance" in modules and member.allows(flow.FINANCE)
        deals = flow.visible_deals(member).select_related("project__client").order_by("-created_at", "id")
        selected = request.query_params.get("deal")
        record = None
        if selected:
            try:
                deal_id = serializers.UUIDField().run_validation(selected)
                deal = flow.target(deals, pk=deal_id)
            except (flow.ScopeMissing, serializers.ValidationError):
                return Response(status=404)
            project = Project.objects.filter(deal=deal).select_related("client").first() if delivery else None
            quote = deal.quotations.order_by("-number").first()
            record = {
                "id": deal.pk, "title": deal.title, "lead": deal.lead.name,
                "quote": {
                    "id": quote.pk, "version": quote.number, "description": quote.description,
                    "amount": str(quote.amount), "currency": quote.currency, "expires_on": quote.expires_on,
                } if quote else None,
                "project": project_data(project, ledger, member, modules) if project else None,
            }
        return Response({
            "delivery": delivery, "sandbox_ledger": ledger,
            "leads": list(visible_leads(member).filter(follow_up__isnull=False, deal__isnull=True)
                          .values("id", "name", "follow_up")[:100]),
            "unscheduled": list(visible_leads(member).filter(follow_up__isnull=True).values("id", "name")[:100]),
            "members": [
                {"id": row.pk, "label": row.user.get_username()}
                for row in Membership.objects.filter(agency_id=workspace_id, active=True, user__is_active=True)
                .exclude(role=Membership.Role.CLIENT).select_related("user").order_by("id")[:100]
            ] if delivery else [],
            "deals": [{"id": deal.pk, "title": deal.title,
                       "client": deal.project.client.company if delivery and hasattr(deal, "project") else None}
                      for deal in deals[:100]],
            "selected": record,
        })


def project_data(project, ledger, member, modules):
    deliverable = project.deliverables.order_by("-version").first()
    invoice = Invoice.objects.filter(project=project, recurring_on__isnull=True).first() if ledger else None
    monthly = list(Invoice.objects.filter(project=project, recurring_on__isnull=False)
                   .order_by("-recurring_on")[:30]) if ledger else []
    schedule = BillingSchedule.objects.filter(project=project).first() if ledger else None
    from apps.campaigns.models import Campaign
    from apps.inbox.services import VIEW as INBOX_VIEW, visible as conversations
    from apps.portal.models import Contract, Milestone

    return {
        "campaigns": list(Campaign.objects.filter(project=project).values_list("title", flat=True)[:20])
            if "campaigns" in modules and member.allows("campaigns.change_campaign") else [],
        "conversations": list(conversations(member).filter(project=project).values_list("title", flat=True)[:20])
            if "inbox" in modules and member.allows(INBOX_VIEW) else [],
        "contracts": list(Contract.objects.filter(share__project=project).values_list("title", flat=True)[:20])
            if "portal" in modules and member.allows("portal.change_projectshare") else [],
        "milestones": list(Milestone.objects.filter(share__project=project).values("title", "due_on", "completed")[:20])
            if "portal" in modules and member.allows("portal.change_projectshare") else [],
        "id": project.pk, "title": project.title, "client": project.client.company,
        "tasks": list(project.tasks.order_by("title", "id").values("id", "title", "assignee_id", "completed_at")),
        "deliverable": {
            "id": deliverable.pk, "version": deliverable.version, "description": deliverable.description,
            "accepted": bool(deliverable.accepted_at), "shared": hasattr(deliverable, "review"),
        } if deliverable else None,
        "billing_schedule": {"amount": str(schedule.amount), "day": schedule.day, "begins_on": schedule.begins_on,
                             "ends_on": schedule.ends_on, "enabled": schedule.enabled} if schedule else None,
        "monthly_invoices": [invoice_record(row) for row in monthly],
        "invoice": invoice_record(invoice) if invoice else None,
    }


def invoice_record(row, reviewer_id=None):
    values = money.totals(row)
    return {"id": row.pk, "number": row.number, "currency": row.currency, "amount": f"{row.amount:.2f}",
            "balance": f'{values["balance"]:.2f}', "paid": f'{values["paid"]:.2f}', "pricing": row.pricing,
            "recurring_on": row.recurring_on, "due_on": row.due_on,
            "refunded": f'{values["refunded"]:.2f}',
            "payments": [
                {"id": payment.pk, "amount": f"{payment.amount:.2f}", "reference": payment.reference,
                 "refunds": [{"id": refund.pk, "amount": f"{refund.amount:.2f}", "reason": refund.reason,
                              "approved_at": refund.approved_at, "reconcile_credit": refund.reconcile_credit,
                              "rejected_at": refund.rejected_at, "rejection_reason": refund.rejection_reason,
                              "reviewable": reviewer_id is not None and refund.requester_id != reviewer_id}
                             for refund in payment.refunds.all()]}
                for payment in row.payments.order_by("-received_at").prefetch_related("refunds")[:60]
            ],
            "credits": [{"number": note.number, "amount": f"{note.amount:.2f}", "reason": note.reason,
                         "cancellation": note.cancellation} for note in row.credits.order_by("-created_at")[:30]]}



class MyTasksView(APIView):
    def get(self, request, workspace_id):
        member = get_object_or_404(Membership, agency_id=workspace_id, user=request.user, active=True)
        if member.role == Membership.Role.CLIENT or "delivery" not in available_modules(workspace_id):
            raise PermissionDenied
        rows = Task.objects.filter(
            assignee=member, project__deal__lead__agency_id=workspace_id,
        ).select_related("project").order_by("completed_at", "id")[:100]
        return Response([
            {"id": row.pk, "title": row.title, "project": row.project.title, "completed_at": row.completed_at, "due_on": row.due_on,
             "overdue": not row.completed_at and bool(row.due_on and row.due_on < timezone.localdate())}
            for row in rows
        ])


class CompleteMyTaskView(APIView):
    def post(self, request, workspace_id, task_id):
        member = get_object_or_404(Membership, agency_id=workspace_id, user=request.user, active=True)
        try:
            result = flow.finish_assigned_task(member, task_id)
        except flow.ScopeMissing:
            return Response(status=404)
        return Response({"id": result.pk})


class CustomerLedgerView(APIView):
    def get(self, request, workspace_id):
        member = get_object_or_404(Membership, agency_id=workspace_id, user=request.user, active=True)
        require_access(member, flow.FINANCE, "finance")
        projects = Project.objects.filter(deal__lead__agency_id=workspace_id).select_related("client").order_by("title", "id")
        selected = request.query_params.get("project")
        record = None
        if selected:
            project = get_object_or_404(projects, pk=serializers.UUIDField().run_validation(selected))
            latest = project.deliverables.order_by("-version").first()
            schedule = BillingSchedule.objects.filter(project=project).values("amount", "day", "begins_on", "ends_on", "enabled").first()
            record = {
                "billing_schedule": schedule,
                "title": project.title, "client": project.client.company, "deal": project.deal_id,
                "approved_deliverable": latest.pk if latest and latest.accepted_at else None,
                "initial_issued": project.invoices.filter(recurring_on__isnull=True).exists(),
                "invoices": [invoice_record(row, member.user_id) for row in project.invoices.order_by("-issued_at", "id")[:60]],
            }
        return Response({
            "sandbox": settings.SANDBOX_LEDGER_ENABLED,
            "projects": list(projects.values("id", "title", "client__company")[:100]),
            "selected": record,
        })

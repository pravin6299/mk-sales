import csv
from decimal import Decimal

from django.conf import settings
from django.http import HttpResponse
from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.agencies.models import Membership
from apps.campaigns.models import Campaign
from apps.journey.models import Project
from apps.platform_core.services import require_access

from . import order_lines, services as svc
from .models import Vendor, VendorQuote


class VendorInput(serializers.Serializer):
    company = serializers.CharField(max_length=120)
    category = serializers.CharField(max_length=80)
    email = serializers.EmailField(allow_blank=True, default="")


class QuoteLineInput(serializers.Serializer):
    description = serializers.CharField(max_length=160)
    quantity = serializers.IntegerField(min_value=1, max_value=1000000)
    unit_price = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal(".01"))


class QuoteInput(QuoteLineInput):
    vendor_id = serializers.UUIDField()
    project_id = serializers.UUIDField()
    campaign_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    description = serializers.CharField(max_length=160)
    quantity = serializers.IntegerField(min_value=1, max_value=1000000, required=False)
    unit_price = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal(".01"), required=False)
    valid_until = serializers.DateField()
    lines = QuoteLineInput(many=True, required=False, max_length=40, allow_empty=False)

    def validate(self, data):
        if not data.get("lines") and not {"quantity", "unit_price"}.issubset(data):
            raise serializers.ValidationError("Supply a quotation line or the single-line quantity and price.")
        return data


class DraftInput(serializers.Serializer):
    quote_id = serializers.UUIDField()
    delivery_due = serializers.DateField()


class IssueInput(serializers.Serializer):
    order_id = serializers.UUIDField()


class ArriveInput(IssueInput):
    reference = serializers.CharField(max_length=80)
    quantity = serializers.IntegerField(min_value=1, max_value=1000000)


class BillInput(ArriveInput):
    due_on = serializers.DateField()


class PayInput(serializers.Serializer):
    bill_id = serializers.UUIDField()
    reference = serializers.CharField(max_length=80)
    amount = serializers.DecimalField(max_digits=16, decimal_places=2, min_value=Decimal(".01"))


class PlanInput(serializers.Serializer):
    project_id = serializers.UUIDField()
    budget = serializers.DecimalField(max_digits=16, decimal_places=2, min_value=Decimal(0))
    confirm = serializers.BooleanField(default=False)


class ExpenseInput(serializers.Serializer):
    project_id = serializers.UUIDField()
    title = serializers.CharField(max_length=120)
    amount = serializers.DecimalField(max_digits=16, decimal_places=2, min_value=Decimal(".01"))
    incurred_on = serializers.DateField()


class RateInput(serializers.Serializer):
    member_id = serializers.IntegerField(min_value=1)
    per_hour = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal(0))


class LaborInput(serializers.Serializer):
    project_id = serializers.UUIDField()
    member_id = serializers.IntegerField(min_value=1)
    reference = serializers.CharField(max_length=80)
    worked_on = serializers.DateField()
    minutes = serializers.IntegerField(min_value=1, max_value=1440)


class ReceiptLineInput(serializers.Serializer):
    line_id = serializers.UUIDField()
    accepted = serializers.IntegerField(min_value=0, max_value=1000000, default=0)
    damaged = serializers.IntegerField(min_value=0, max_value=1000000, default=0)
    rejected = serializers.IntegerField(min_value=0, max_value=1000000, default=0)
    explanation = serializers.CharField(max_length=240, allow_blank=True, default="")

    def validate(self, data):
        if not (data["accepted"] or data["damaged"] or data["rejected"]):
            raise serializers.ValidationError("Record at least one unit.")
        if (data["damaged"] or data["rejected"]) and not data["explanation"]:
            raise serializers.ValidationError("Explain damaged or rejected units.")
        return data


class ReceiveLinesInput(IssueInput):
    reference = serializers.CharField(max_length=80)
    lines = ReceiptLineInput(many=True, allow_empty=False, max_length=40)


class MatchLineInput(serializers.Serializer):
    line_id = serializers.UUIDField()
    quantity = serializers.IntegerField(min_value=1, max_value=1000000)


class BillLinesInput(IssueInput):
    reference = serializers.CharField(max_length=80)
    due_on = serializers.DateField()
    lines = MatchLineInput(many=True, allow_empty=False, max_length=40)


class AmendmentLineInput(MatchLineInput):
    quantity = serializers.IntegerField(min_value=0, max_value=1000000)


class ChangeInput(IssueInput):
    reference = serializers.CharField(max_length=80)
    reason = serializers.CharField(max_length=240)
    lines = AmendmentLineInput(many=True, max_length=40, default=list)
    cancel = serializers.BooleanField(default=False)


class DiscrepancyInput(serializers.Serializer):
    receipt_id = serializers.UUIDField()
    reason = serializers.CharField(max_length=240)


COMMANDS = {
    "receive-lines": (ReceiveLinesInput, order_lines.receive),
    "bill-lines": (BillLinesInput, order_lines.bill),
    "order-change": (ChangeInput, order_lines.change),
    "review-discrepancy": (DiscrepancyInput, order_lines.review),
    "vendor": (VendorInput, svc.vendor), "quote": (QuoteInput, svc.quote), "draft": (DraftInput, svc.draft),
    "issue": (IssueInput, svc.issue), "receive": (ArriveInput, svc.receive), "bill": (BillInput, svc.bill),
    "pay": (PayInput, svc.pay), "plan": (PlanInput, svc.plan), "expense": (ExpenseInput, svc.expense),
    "rate": (RateInput, svc.rate), "labor": (LaborInput, svc.labor),
}


def member_for(request, workspace_id):
    return get_object_or_404(Membership, agency_id=workspace_id, user=request.user, active=True)


def projects(member):
    return Project.objects.filter(deal__lead__agency_id=member.agency_id).order_by("title", "id")


class CommandView(APIView):
    def post(self, request, workspace_id, command):
        member = member_for(request, workspace_id)
        if command not in COMMANDS:
            return Response(status=404)
        input_type, handler = COMMANDS[command]
        schema = input_type(data=request.data)
        schema.is_valid(raise_exception=True)
        try:
            row = handler(member, **schema.validated_data)
        except svc.Conflict as exc:
            return Response({"detail": str(exc)}, status=409)
        return Response({"id": row.pk})


class ProcurementView(APIView):
    def get(self, request, workspace_id):
        member = member_for(request, workspace_id)
        require_access(member, svc.MANAGE, "procurement")
        vendors = Vendor.objects.filter(agency_id=workspace_id).order_by("company", "id")
        selected = request.query_params.get("vendor")
        detail = None
        if selected:
            key = serializers.UUIDField().run_validation(selected)
            vendor = get_object_or_404(vendors, pk=key)
            orders = svc.orders(member).filter(quote__vendor=vendor).select_related("quote__project")
            detail = {
                "company": vendor.company, "email": vendor.email, "category": vendor.category,
                "quotes": [
                    {"id": quote.pk, "description": quote.description, "quantity": quote.quantity,
                     "unit_price": str(quote.unit_price), "valid_until": quote.valid_until,
                     "lines": list(quote.lines.values("description", "quantity", "unit_price"))}
                    for quote in VendorQuote.objects.filter(vendor=vendor, project__deal__lead__agency_id=workspace_id)[:100]
                ],
                "orders": [
                    {"id": order.pk, "description": order.quote.description, "status": order.status,
                     "due": order.delivery_due, "ordered": svc.total(order.lines, "ordered") if order.lines.exists() else order.quote.quantity,
                     "lines": [
                         {"id": line.pk, "title": line.source.description, "ordered": line.ordered,
                          "accepted": svc.total(line.receipts, "accepted"), "billed": svc.total(line.bill_lines, "quantity")}
                         for line in order.lines.select_related("source")
                     ],
                     "discrepancies": [
                         {"id": receipt.pk, "reference": receipt.reference, "reviewed": hasattr(receipt, "exception_review"),
                          "can_review": member.allows(svc.POST) and receipt.recorded_by_id != member.pk,
                          "lines": list(receipt.lines.values("line__source__description", "damaged", "rejected", "explanation"))}
                         for receipt in order.receipts.filter(Q(lines__damaged__gt=0) | Q(lines__rejected__gt=0)).distinct()[:50]
                     ],
                     "changes": list(order.changes.values("reference", "reason", "changed_at")[:30]),
                     "received": svc.total(order.receipts, "quantity"),
                     "bills": [{
                         "id": bill.pk, "reference": bill.reference, "amount": str(bill.amount),
                         "balance": str(bill.amount - svc.total(bill.payments, "amount")),
                         "due_on": bill.due_on,
                     } for bill in order.bills.all()[:50]] if member.allows(svc.POST) else []}
                    for order in orders[:100]
                ],
            }
        return Response({
            "sandbox": settings.SANDBOX_LEDGER_ENABLED, "can_post": member.allows(svc.POST),
            "vendors": list(vendors.values("id", "company")[:100]), "vendor": detail,
            "projects": list(projects(member).values("id", "title")[:100]),
            "campaigns": list(Campaign.objects.filter(project__in=projects(member)).values("id", "title", "project_id")[:100]),
        })


def safe_cell(value):
    value = str(value)
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value


class CostingView(APIView):
    def get(self, request, workspace_id):
        member = member_for(request, workspace_id)
        require_access(member, svc.COST, "costing")
        selected = request.query_params.get("project")
        numbers = None
        if selected:
            key = serializers.UUIDField().run_validation(selected)
            project = svc.project_for(member, key)
            numbers = svc.snapshot(member, project)
            if request.query_params.get("download") == "csv":
                output = HttpResponse(content_type="text/csv")
                output["Content-Disposition"] = 'attachment; filename="project-profitability.csv"'
                output["Cache-Control"] = "private, no-store"
                writer = csv.writer(output)
                writer.writerow(["Project", safe_cell(project.title)])
                writer.writerows((field, str(value) if value is not None else "") for field, value in numbers.items())
                return output
        return Response({
            "sandbox": settings.SANDBOX_LEDGER_ENABLED, "numbers": numbers,
            "projects": list(projects(member).values("id", "title")[:100]),
            "staff": list(Membership.objects.filter(agency_id=workspace_id, active=True)
                          .exclude(role=Membership.Role.CLIENT).values("id", "user__username")[:100]),
        })

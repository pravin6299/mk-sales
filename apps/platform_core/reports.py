import csv
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.db.models import Count, Exists, OuterRef, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.agencies.models import Membership
from apps.campaigns.models import Campaign
from apps.crm.models import Lead
from apps.flowengine.models import Execution
from apps.journey.models import CreditNote, Deal, Deliverable, Invoice, Payment, Project, Refund, Task, Quotation
from apps.procurement.models import DirectCost, LaborCost, VendorBill, VendorPayment
from apps.procurement.services import snapshot

from .models import AuditEntry
from .services import available_modules, require_access


def bounds(request, today):
    def get(name, default):
        raw = request.query_params.get(name)
        if raw is None:
            return default
        try:
            return date.fromisoformat(raw)
        except ValueError as exc:
            raise serializers.ValidationError({name: "Enter a valid date."}) from exc

    start, end = get("from", today - timedelta(days=29)), get("to", today)
    if start > end or (end - start).days > 366:
        raise serializers.ValidationError("Select an ordered date range up to 366 days.")
    return start, end


def currency_totals(buckets, field_key, rows, currency_path, amount):
    for row in rows.values(currency_path).annotate(total=Sum(amount)):
        buckets[row[currency_path]][field_key] = row["total"]


class OwnerReport(APIView):
    def get(self, request, workspace_id):
        member = get_object_or_404(Membership, agency_id=workspace_id, user=request.user, active=True)
        require_access(member, "crm.manage_leads", "crm")
        modules = available_modules(workspace_id)
        zone = ZoneInfo(member.agency.timezone)
        today = timezone.localdate(timezone=zone)
        start, end = bounds(request, today)
        with timezone.override(zone):
            result = self.build(member, modules, start, end, today)
        if request.query_params.get("download") == "csv":
            response = HttpResponse(content_type="text/csv")
            response["Content-Disposition"] = 'attachment; filename="agency-period-report.csv"'
            response["Cache-Control"] = "private, no-store"
            writer = csv.writer(response)
            writer.writerow(["From", start, "To", end])
            writer.writerows(("metric", key, value) for key, value in result["metrics"].items())
            for row in result["currency"]:
                writer.writerows(("currency", row["currency"], key, value) for key, value in row.items() if key != "currency")
            return response
        return Response(result)

    def build(self, member, modules, start, end, today):
        workspace = member.agency_id
        scopes = {"from": start, "to": end}
        metric = {
            "leads_received": Lead.objects.filter(agency_id=workspace, created_at__date__range=(start, end)).count(),
            "deals_opened": Deal.objects.filter(lead__agency_id=workspace, created_at__date__range=(start, end)).count(),
        }
        project = Project.objects.filter(deal__lead__agency_id=workspace)
        workload, verified_profit = [], []
        stages = Deal.objects.filter(lead__agency_id=workspace, lead__archived=False).annotate(
            quoted=Exists(Quotation.objects.filter(deal_id=OuterRef("pk"))),
        )
        pipeline = {"Open deals": stages.filter(project__isnull=True, quoted=False).count(),
                    "Awaiting conversion": stages.filter(project__isnull=True, quoted=True).count(),
                    "Converted": stages.filter(project__isnull=False).count()}
        activity_actions = {"lead.created", "lead.details.updated", "lead.archived", "lead.followup.scheduled", "lead.assigned"}
        if "delivery" in modules and member.allows("journey.change_project"):
            activity_actions.update({"deal.won", "client.details.updated", "task.completed", "task.assigned"})
        if "portal" in modules and member.allows("portal.change_projectshare"):
            activity_actions.update({"portal.review.shared", "portal.review.decided", "portal.ticket.opened", "portal.ticket.resolved"})
        recent_activity = list(AuditEntry.objects.filter(agency_id=workspace, action__in=activity_actions)
                               .order_by("-created_at", "-id").values("id", "action", "created_at")[:8])
        automation_health = {}

        attention = {
            "follow_ups": list(Lead.objects.filter(agency_id=workspace, archived=False,
                follow_up__lte=today).exclude(status=Lead.Status.CLOSED).order_by("follow_up", "id")
                .values("id", "name", "follow_up")[:8]),
            "deliveries": [],
        }
        if "delivery" in modules and member.allows("journey.change_project"):
            attention["deliveries"] = list(Task.objects.filter(
                project__in=project, completed_at__isnull=True, due_on__lte=today + timedelta(days=7),
            ).order_by("due_on", "id").values("title", "due_on", "project_id", "project__title")[:8])
            metric["active_projects"] = project.filter(tasks__completed_at__isnull=True, tasks__isnull=False).distinct().count()
            active = Task.objects.filter(project__in=project, completed_at__isnull=True)
            metric["overdue_tasks_now"] = active.filter(due_on__lt=today).count()
            # Compare to the latest version in the same project, including unshared revisions.
            approvals = Deliverable.objects.filter(project__in=project, accepted_at__isnull=True,
                review__isnull=False, review__decision__isnull=True,
            ).annotate(has_later=Exists(Deliverable.objects.filter(project_id=OuterRef("project_id"),
                version__gt=OuterRef("version")))).filter(has_later=False)
            metric["pending_approvals_now"] = approvals.count()
            attention["approvals"] = list(approvals.order_by("pk").values("description", "project_id", "project__title")[:8])
            workload = list(active.filter(assignee__agency_id=workspace).values("assignee_id", "assignee__user__username")
                            .annotate(tasks=Count("id"), overdue=Count("id", filter=Q(due_on__lt=today))).order_by("-tasks")[:50])
        if "campaigns" in modules and member.allows("campaigns.change_campaign"):
            metric["campaigns_in_period"] = Campaign.objects.filter(
                project__in=project, starts_on__lte=end, ends_on__gte=start,
            ).count()
        if "automation" in modules and member.allows("flowengine.change_definition"):
            executions = Execution.objects.filter(event__agency_id=workspace, version__definition__agency_id=workspace,
                                                 created_at__date__range=(start, end))
            automation_health = dict(executions.values("status").annotate(count=Count("id")).values_list("status", "count"))
            metric["failed_automations_in_period"] = automation_health.get(Execution.Status.DEAD, 0)
        amounts = defaultdict(dict)
        if "finance" in modules and member.allows("journey.add_invoice"):
            invoices = Invoice.objects.filter(project__in=project)
            balances = defaultdict(dict)
            currency_totals(balances, "issued", invoices, "currency", "amount")
            currency_totals(balances, "credited", CreditNote.objects.filter(invoice__in=invoices), "invoice__currency", "amount")
            currency_totals(balances, "paid", Payment.objects.filter(invoice__in=invoices), "invoice__currency", "amount")
            currency_totals(balances, "refunded", Refund.objects.filter(
                payment__invoice__in=invoices, approved_at__isnull=False), "payment__invoice__currency", "amount")
            for currency, row in balances.items():
                amounts[currency]["receivable"] = row.get("issued", 0) - row.get("credited", 0) - row.get("paid", 0) + row.get("refunded", 0)
            if "procurement" in modules and member.allows("procurement.change_purchaseorder"):
                vendors = defaultdict(dict)
                bills = VendorBill.objects.filter(order__quote__project__in=project, order__quote__vendor__agency_id=workspace)
                currency_path = "order__quote__project__client__quotation__currency"
                currency_totals(vendors, "billed", bills, currency_path, "amount")
                currency_totals(vendors, "settled", VendorPayment.objects.filter(bill__in=bills), f"bill__{currency_path}", "amount")
                for currency, row in vendors.items():
                    amounts[currency]["vendor_payable"] = row.get("billed", 0) - row.get("settled", 0)
            currency_totals(amounts, "invoiced", invoices.filter(issued_at__date__range=(start, end)), "currency", "amount")
            currency_totals(amounts, "credits_issued", CreditNote.objects.filter(
                invoice__in=invoices, created_at__date__range=(start, end),
            ), "invoice__currency", "amount")
            currency_totals(amounts, "collected", Payment.objects.filter(
                invoice__in=invoices, received_at__date__range=(start, end),
            ), "invoice__currency", "amount")
            currency_totals(amounts, "refunded", Refund.objects.filter(
                payment__invoice__in=invoices, approved_at__date__range=(start, end),
            ), "payment__invoice__currency", "amount")
            for row in amounts.values():
                if "refunded" in row or "collected" in row:
                    row["net_collected"] = row.get("collected", Decimal(0)) - row.get("refunded", Decimal(0))
            if "costing" in modules and member.allows("procurement.change_projectcostplan"):
                currency_totals(amounts, "vendor_expenses", VendorBill.objects.filter(
                    order__quote__project__in=project, order__quote__vendor__agency_id=workspace,
                    posted_at__date__range=(start, end),
                ), "order__quote__project__client__quotation__currency", "amount")
                currency_totals(amounts, "direct_expenses", DirectCost.objects.filter(
                    project__in=project, incurred_on__range=(start, end),
                ), "project__client__quotation__currency", "amount")
                currency_totals(amounts, "internal_time_cost", LaborCost.objects.filter(
                    project__in=project, worked_on__range=(start, end), member__agency_id=workspace,
                ), "project__client__quotation__currency", "amount")
                for item in project.filter(projectcostplan__confirmed_at__isnull=False, invoices__issued_at__date__range=(start, end)).distinct().select_related("client__quotation")[:25]:
                    values = snapshot(member, item)
                    if values["profit"] is not None:
                        verified_profit.append({"title": item.title, "currency": values["currency"],
                                                "lifetime_profit": values["profit"], "margin": values["margin"]})
        return {
            **scopes, "today": today, "pipeline": pipeline, "automation_health": automation_health, "recent_activity": recent_activity, "attention": attention, "metrics": metric, "workload": workload, "verified_projects": verified_profit,
            "currency": [{"currency": key, **{name: str(value or Decimal(0)) for name, value in values.items()}}
                         for key, values in sorted(amounts.items())],
        }


class EmployeeProfile(APIView):
    def get(self, request, workspace_id, employee_id):
        viewer = get_object_or_404(Membership, agency_id=workspace_id, user=request.user, active=True)
        require_access(viewer, "journey.change_project", "delivery")
        employee = get_object_or_404(Membership.objects.exclude(role="client").select_related("user"),
                                     agency_id=workspace_id, pk=employee_id)
        rows = Task.objects.filter(assignee=employee, project__deal__lead__agency_id=workspace_id)
        current = rows.filter(completed_at__isnull=True)
        history = list(rows.order_by("-completed_at", "id")
                       .values("title", "due_on", "completed_at", "project__title")[:100])
        return Response({
            "name": employee.user.get_full_name() or employee.user.get_username(),
            "role": employee.get_role_display(), "active": employee.active,
            "open_tasks": current.count(), "tasks": history,
        })

from django.db.models import Case, CharField, Count, Exists, F, Max, Min, OuterRef, Q, Subquery, Value, When
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.agencies.models import Membership
from apps.campaigns.models import Campaign
from apps.procurement.models import Vendor
from apps.crm.models import Lead
from apps.crm.services import visible_leads
from apps.journey.models import Client, Deliverable, Invoice, Project, Quotation
from apps.journey.services import DELIVERY, FINANCE, SALES, visible_deals

from .services import available_modules, require_access
from apps.journey.ledger import totals


class RecordDirectory(APIView):
    def get(self, request, workspace_id, kind):
        member = get_object_or_404(Membership, agency_id=workspace_id, user=request.user, active=True)
        independent = {"campaigns": ("campaigns.change_campaign", "campaigns"),
                       "procurement": ("procurement.change_purchaseorder", "procurement"),
                       "ledger": (FINANCE, "finance"), "costing": ("procurement.change_projectcostplan", "costing")}
        require_access(member, *independent.get(kind, (SALES, "crm")))
        if kind in {"clients", "projects", "creative", "team"}:
            require_access(member, DELIVERY, "delivery")
        term = request.query_params.get("q", "").strip()[:100]
        page = serializers.IntegerField(min_value=1, max_value=5000).run_validation(request.query_params.get("page", "1"))
        status = request.query_params.get("status", "")
        leads = visible_leads(member)
        deals = visible_deals(member)
        projects = Project.objects.filter(deal__in=deals)
        detail = kind
        choices = {}
        status_key = None
        extra = {}
        modules = available_modules(workspace_id)
        if kind == "leads":
            rows = leads.filter(Q(name__icontains=term) | Q(email__icontains=term) | Q(phone__icontains=term))
            rows = rows.annotate(latest_quote=Subquery(Quotation.objects.filter(deal__lead_id=OuterRef("pk")).order_by("-number").values("amount")[:1]))
            extra = {"phone": "phone", "email": "email", "source": "source",
                     "assignee": "assignee__user__username", "deal_value": "latest_quote"}
            label, related, destination = "name", "follow_up", "pk"
            status_key, choices = "status", dict(Lead.Status.choices)
        elif kind == "journey":
            rows = deals.filter(title__icontains=term).annotate(has_quote=Exists(Quotation.objects.filter(deal_id=OuterRef("pk")))).annotate(stage=Case(
                When(project__isnull=False, then=Value("project")),
                When(has_quote=True, then=Value("quoted")),
                default=Value("open"), output_field=CharField(),
            )).distinct()
            rows = rows.annotate(latest_quote=Subquery(Quotation.objects.filter(deal_id=OuterRef("pk")).order_by("-number").values("amount")[:1]))
            extra = {"client": "project__client__company", "deal_value": "latest_quote", "follow_up": "lead__follow_up"}
            label, related, destination = "title", "lead__name", "pk"
            status_key, choices = "stage", {"open": "Open", "quoted": "Quoted", "project": "Converted"}
        elif kind == "quotations":
            rows = Quotation.objects.filter(deal__in=deals).filter(
                Q(description__icontains=term) | Q(deal__title__icontains=term),
            ).annotate(adopted=Exists(Client.objects.filter(quotation_id=OuterRef("pk"))))
            rows = rows.annotate(quote_state=Case(When(adopted=True, then=Value("accepted")), default=Value("saved"), output_field=CharField()))
            status_key, choices = "quote_state", {"accepted": "Accepted", "saved": "Saved version"}
            extra = {"expires": "expires_on"}
            label, related, destination = "description", "deal__title", "deal_id"
        elif kind == "clients":
            rows = Client.objects.filter(project__in=projects).filter(
                Q(company__icontains=term) | Q(contact_email__icontains=term),
            ).annotate(project_count=Count("project", distinct=True, filter=Q(project__in=projects)),
                       last_lead_change=Max("project__deal__lead__updated_at", filter=Q(project__in=projects)))
            extra = {"email": "contact_email", "projects": "project_count", "last_change": "last_lead_change"}
            label, related, destination = "company", "contact_email", "pk"
        elif kind in {"projects", "creative"}:
            rows = projects.filter(Q(title__icontains=term) | Q(client__company__icontains=term))
            if kind == "creative":
                rows = rows.filter(deliverables__isnull=False).distinct()
            rows = rows.annotate(
                task_count=Count("tasks", distinct=True),
                completed_tasks=Count("tasks", distinct=True, filter=Q(tasks__completed_at__isnull=False)),
                next_due=Min("tasks__due_on", filter=Q(tasks__completed_at__isnull=True)),
                campaign_owner=Subquery(Campaign.objects.filter(project_id=OuterRef("pk"), manager__agency_id=workspace_id)
                                       .order_by("-starts_on", "pk").values("manager__user__username")[:1]),
                latest_approval=Subquery(Deliverable.objects.filter(project_id=OuterRef("pk"))
                                        .order_by("-version").annotate(approval=Case(
                                            When(accepted_at__isnull=False, then=Value("Approved")),
                                            When(review__decision__choice="revision", then=Value("Revision requested")),
                                            When(review__decision__choice="rejected", then=Value("Rejected")),
                                            default=Value("Pending"), output_field=CharField(),
                                        )).values("approval")[:1]),
            ).annotate(work_state=Case(
                When(task_count=0, then=Value("planning")),
                When(completed_tasks__lt=F("task_count"), then=Value("active")),
                default=Value("tasks_done"), output_field=CharField(),
            ))
            status_key, choices = "work_state", {"planning": "Planning", "active": "Work in progress", "tasks_done": "Tasks complete"}
            extra = {"total": "task_count", "done": "completed_tasks", "next_due": "next_due",
                     "approval": "latest_approval", "campaign_owner": "campaign_owner"}
            label, related, destination = "title", "client__company", "pk" if kind == "projects" else "deal_id"
        elif kind == "team":
            rows = Membership.objects.filter(agency_id=workspace_id, active=True, user__is_active=True,
                                             user__username__icontains=term).exclude(role=Membership.Role.CLIENT)
            rows = rows.annotate(open_tasks=Count("task", filter=Q(task__completed_at__isnull=True, task__project__in=projects), distinct=True))
            extra = {"open_tasks": "open_tasks"}
            label, related, destination = "user__username", "role", "pk"
        elif kind == "campaigns":
            rows = Campaign.objects.filter(project__deal__lead__agency_id=workspace_id).filter(
                Q(title__icontains=term) | Q(kind__icontains=term) | Q(project__title__icontains=term),
            ).annotate(campaign_state=Case(
                When(starts_on__gt=timezone.localdate(), then=Value("upcoming")),
                When(ends_on__lt=timezone.localdate(), then=Value("ended")),
                default=Value("active"), output_field=CharField(),
            ))
            status_key, choices = "campaign_state", {"upcoming": "Upcoming", "active": "In schedule", "ended": "Schedule ended"}
            extra = {"type": "kind", "starts": "starts_on", "ends": "ends_on", "manager": "manager__user__username"}
            label, related, destination = "title", "project__title", "pk"
        elif kind == "procurement":
            rows = Vendor.objects.filter(agency_id=workspace_id).filter(Q(company__icontains=term) | Q(category__icontains=term))
            extra = {"email": "email"}
            label, related, destination = "company", "category", "pk"
        elif kind in {"ledger", "costing"}:
            rows = Project.objects.filter(deal__lead__agency_id=workspace_id).filter(
                Q(title__icontains=term) | Q(client__company__icontains=term),
            ).annotate(finance_state=Case(
                When(invoices__isnull=False, then=Value("invoiced")), default=Value("unbilled"),
                output_field=CharField(),
            )).distinct()
            status_key, choices = "finance_state", {"invoiced": "Invoiced", "unbilled": "Unbilled"}
            label, related, destination = "title", "client__company", "pk"
        else:
            raise NotFound
        record_id = request.query_params.get("record")
        if record_id:
            if kind != "quotations":
                raise NotFound
            rows = rows.filter(pk=serializers.UUIDField().run_validation(record_id))
        if status:
            if status not in choices:
                raise serializers.ValidationError({"status": "Unknown status."})
            rows = rows.filter(**{status_key: status})
        fields = {"pk", label, related, destination, *extra.values()}
        if status_key:
            fields.add(status_key)
        if detail == "quotations":
            fields.update({"number", "amount", "currency", "adopted"})
        offset = (page - 1) * 20
        results = list(rows.order_by(label, "pk").values(*sorted(fields))[offset:offset + 21])
        if record_id and not results:
            raise NotFound
        money = {}
        if kind in {"clients", "ledger"} and "finance" in modules and member.allows(FINANCE):
            relation = "project__client_id" if kind == "clients" else "project_id"
            scope = {f"{relation}__in": [row["pk"] for row in results[:20]], "project__deal__lead__agency_id": workspace_id}
            if kind == "clients":
                scope["project__in"] = projects
            invoices = Invoice.objects.filter(**scope).select_related("project").prefetch_related("credits", "payments__refunds")
            for invoice in invoices:
                key = invoice.project.client_id if kind == "clients" else invoice.project_id
                by_currency = money.setdefault(key, {})
                values = totals(invoice, prefetched=True)
                bucket = by_currency.setdefault(invoice.currency, {"balance": 0, "paid": 0})
                bucket["balance"] += values["balance"]
                bucket["paid"] += values["paid"]
        return Response({"more": len(results) > 20, "filters": choices, "records": [{
            "id": item["pk"], "target": item[destination], "title": item[label], "context": item[related],
            "status": choices.get(item.get(status_key)) if status_key else
            ("Accepted" if item["adopted"] else "Issued") if detail == "quotations" else None,
            "amount": f'{item["currency"]} {item["amount"]:.2f}' if detail == "quotations" else None,
            "version": item.get("number"),
            "details": {
                **{name: (Lead.Source(item[field]).label if name == "source" else item[field]) for name, field in extra.items()},
                **({key: " · ".join(f"{currency} {values[key]:.2f}" for currency, values in sorted(money[item["pk"]].items()))
                    for key in ("balance", "paid")} if item["pk"] in money else {}),
            },
        } for item in results[:20]]})

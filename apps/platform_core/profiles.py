from django.db.models import Q
from rest_framework import serializers
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.agencies.models import Membership
from apps.campaigns.models import Campaign, ContentItem, CreativeAsset
from apps.crm.services import visible_leads
from apps.documents.models import LeadAttachment
from apps.flowengine.models import Execution
from apps.inbox.services import VIEW as INBOX_VIEW, visible as conversations
from apps.journey import services as journey
from apps.journey.models import Client, Deliverable, Invoice, Payment, Project, Quotation, Task
from apps.portal.models import Contract, Decision, Milestone, SupportTicket
from apps.procurement.models import PurchaseOrder, Receipt, Vendor, VendorBill, VendorPayment, VendorQuote

from .models import AuditEntry
from .services import available_modules


class BusinessProfile(APIView):
    def get(self, request, workspace_id, kind, record_id):
        member = get_object_or_404(Membership, agency_id=workspace_id, user=request.user, active=True)
        if member.role == Membership.Role.CLIENT:
            raise PermissionDenied
        modules = available_modules(workspace_id)
        identifier = (serializers.IntegerField(min_value=1) if kind == "employee" else serializers.UUIDField()).run_validation(record_id)
        navigation = None
        actions = []
        requested = request.query_params.get("section")
        page = serializers.IntegerField(min_value=1, max_value=5000).run_validation(request.query_params.get("page", "1"))
        if page != 1 and not requested:
            raise serializers.ValidationError({"section": "Choose a profile section to paginate."})

        def allowed(module, permission):
            return module in modules and member.allows(permission)

        leads = visible_leads(member)
        projects = Project.objects.filter(deal__lead__in=leads)
        campaigns = Campaign.objects.filter(project__deal__lead__agency_id=workspace_id)
        project_scope = projects.none()
        lead_scope = leads.none()
        campaign_scope = campaigns.none()
        sections = []
        subjects = [record_id]

        def add(title, queryset, label, fields=(), destination=None, order="pk"):
            if requested and requested != title and requested not in {"Activity", "Automation history", "Timeline"}:
                return
            source = queryset.order_by(order, "pk").values("pk", label, *fields)
            first = list(source[:21])
            subjects.extend(str(row["pk"]) for row in first[:20])
            if requested and requested != title and not (requested == "Timeline" and title in {"Activity", "Automation history"}):
                return
            offset = 0 if requested == "Timeline" else (page - 1) * 20
            rows = list(source[offset:offset + 21]) if offset else first
            if rows or (requested == title and first):
                sections.append({"title": title, "page": page, "more": len(rows) > 20, "rows": [
                    {"id": row["pk"], "label": row[label], "destination": destination,
                     "details": {field: row[field] for field in fields}} for row in rows[:20]
                ]})

        if kind == "lead":
            record = get_object_or_404(leads, pk=identifier)
            title, detail = record.name, {"Status": record.get_status_display(), "Follow-up": record.follow_up,
                                          "Phone": record.phone, "Email": record.email, "Source": record.get_source_display(),
                                          "Requirements": record.interested_service, "Notes": record.notes,
                                          "Assigned to": record.assignee.user.get_username() if record.assignee else None}
            if allowed("crm", "crm.change_lead"):
                actions.append("edit-lead")
            if allowed("crm", "crm.manage_leads") and not hasattr(record, "deal"):
                actions.append("archive-lead")
            lead_scope = leads.filter(pk=record.pk)
            project_scope = projects.filter(deal__lead=record)
            if member.allows(journey.SALES) and (hasattr(record, "deal") or record.status != record.Status.CLOSED):
                navigation = {"section": "journey", "id": record.deal.pk if hasattr(record, "deal") else f"new/{record.pk}",
                              "label": "Open deal" if hasattr(record, "deal") else "Open a deal" if record.follow_up else "Schedule a follow-up"}
        elif kind in {"client", "project"} and allowed("delivery", journey.DELIVERY):
            if kind == "client":
                record = get_object_or_404(Client.objects.filter(project__in=projects).distinct(), pk=identifier)
                actions.append("edit-client")
                project_scope = projects.filter(client=record)
                source = project_scope.select_related("deal__lead").first()
                contact = source.deal.lead if source else None
                title, detail = record.company, {"Contact email": record.contact_email}
                if contact:
                    detail.update({"Inquiry": contact.name, "Contact phone": contact.phone,
                                   "Contact email": record.contact_email or contact.email})
            else:
                record = get_object_or_404(projects.select_related("client"), pk=identifier)
                title, detail = record.title, {"Client": record.client.company}
                add("Client", Client.objects.filter(pk=record.client_id), "company", destination="client")
                project_scope = projects.filter(pk=record.pk)
                tasks = list(record.tasks.values("completed_at", "due_on", "assignee__user__username"))
                open_tasks = [task for task in tasks if task["completed_at"] is None]
                deadlines = [task["due_on"] for task in open_tasks if task["due_on"]]
                detail.update({"Tasks complete": f"{len(tasks) - len(open_tasks)} of {len(tasks)}",
                               "Next task due": min(deadlines, default=None),
                               "Assigned team": ", ".join(sorted({task["assignee__user__username"] for task in open_tasks})) or None})
                if member.allows(journey.SALES):
                    navigation = {"section": "journey", "id": record.deal_id}
        elif kind == "campaign" and allowed("campaigns", "campaigns.change_campaign"):
            record = get_object_or_404(campaigns, pk=identifier)
            title, detail = record.title, {"Type": record.kind, "Objective": record.objective,
                                          "Starts": record.starts_on, "Ends": record.ends_on}
            navigation = {"section": "campaigns", "id": record.pk}
            campaign_scope = campaigns.filter(pk=record.pk)
            project_scope = projects.filter(pk=record.project_id)
        elif kind == "employee" and "delivery" in modules:
            staff = Membership.objects.filter(agency_id=workspace_id, active=True).exclude(role=Membership.Role.CLIENT)
            if not member.allows(journey.DELIVERY):
                staff = staff.filter(pk=member.pk)
            record = get_object_or_404(staff.select_related("user"), pk=identifier)
            title, detail = record.user.get_username(), {"Role": record.get_role_display()}
            lead_scope = leads.filter(assignee=record)
            add("Pending tasks", Task.objects.filter(assignee=record, project__deal__lead__agency_id=workspace_id,
                                                    completed_at__isnull=True), "title", ("due_on",))
            project_scope = projects.filter(tasks__assignee=record).distinct()
        elif kind == "vendor" and allowed("procurement", "procurement.change_purchaseorder"):
            record = get_object_or_404(Vendor, agency_id=workspace_id, pk=identifier)
            title, detail = record.company, {"Category": record.category, "Email": record.email}
            navigation = {"section": "procurement", "id": record.pk}
            quotes = VendorQuote.objects.filter(vendor=record, project__deal__lead__agency_id=workspace_id)
            orders = PurchaseOrder.objects.filter(quote__in=quotes)
            add("Supplier quotations", quotes, "description", ("quantity", "unit_price", "valid_until"))
            add("Purchase orders", orders, "quote__description", ("status", "delivery_due"))
            add("Receipts", Receipt.objects.filter(order__in=orders), "reference", ("quantity", "created_at"))
            if allowed("finance", journey.FINANCE):
                bills = VendorBill.objects.filter(order__in=orders)
                add("Supplier bills", bills, "reference", ("amount", "due_on"))
                add("Supplier payments", VendorPayment.objects.filter(bill__in=bills), "reference", ("amount", "paid_at"))
            project_scope = projects.filter(pk__in=quotes.values("project_id"))
        else:
            raise NotFound

        lead_scope = leads.filter(Q(pk__in=lead_scope.values("pk")) | Q(deal__project__in=project_scope))
        add("Leads and follow-ups", lead_scope, "name", ("status", "follow_up"), "lead")
        if allowed("delivery", journey.DELIVERY):
            add("Projects", project_scope, "title", destination="project")
            add("Quotations", Quotation.objects.filter(deal__lead__in=lead_scope), "description", ("number", "amount", "currency"))
            add("Open tasks", Task.objects.filter(project__in=project_scope, completed_at__isnull=True), "title", ("due_on",))
            add("Deliverables", Deliverable.objects.filter(project__in=project_scope), "description", ("version", "accepted_at"))
        if allowed("campaigns", "campaigns.change_campaign"):
            if kind != "campaign":
                campaign_scope = campaigns.filter(project__in=project_scope)
                add("Campaigns", campaign_scope, "title", ("kind", "starts_on", "ends_on"), "campaign")
            add("Creative assets", CreativeAsset.objects.filter(campaign__in=campaign_scope), "title")
            add("Content calendar", ContentItem.objects.filter(campaign__in=campaign_scope), "title", ("channel", "status", "deadline"))
        if allowed("portal", "portal.change_projectshare"):
            add("Contracts", Contract.objects.filter(share__project__in=project_scope), "title", ("renewal_on",))
            add("Milestones", Milestone.objects.filter(share__project__in=project_scope), "title", ("due_on", "completed"))
            add("Support requests", SupportTicket.objects.filter(share__project__in=project_scope), "subject", ("created_at", "resolved_at"))
            add("Client approvals", Decision.objects.filter(review__share__project__in=project_scope),
                "review__deliverable__description", ("choice", "created_at"))
        if allowed("inbox", INBOX_VIEW):
            add("Conversations", conversations(member).filter(Q(lead__in=lead_scope) | Q(project__in=project_scope)),
                "title", ("channel", "last_activity"), "inbox")
        if allowed("crm", "crm.view_lead"):
            add("Scanned documents", LeadAttachment.objects.filter(lead__in=lead_scope, scan_state=LeadAttachment.ScanState.CLEAN),
                "filename", ("created_at", "lead_id"), "file")
        if allowed("finance", journey.FINANCE):
            invoices = Invoice.objects.filter(project__in=project_scope)
            add("Invoices", invoices, "number", ("currency", "amount", "due_on"))
            add("Recorded payments", Payment.objects.filter(invoice__in=invoices), "reference", ("amount", "received_at"))
        if "crm" in modules and (member.allows("crm.manage_leads") or kind == "lead"):
            activity_subjects = subjects if member.allows("crm.manage_leads") else [record_id]
            add("Activity", AuditEntry.objects.filter(agency_id=workspace_id, subject_id__in=activity_subjects),
                "action", ("created_at",), order="-created_at")
        if allowed("automation", "flowengine.change_definition"):
            event_scope = Q(event__subject_id__in=[value for value in subjects if len(value) == 36])
            add("Automation history", Execution.objects.filter(event_scope, event__agency_id=workspace_id),
                "event__type", ("status", "created_at"), order="-created_at")
        if requested in (None, "Timeline"):
            streams = [section for section in sections if section["title"] in {"Activity", "Automation history"}]
            sections = [section for section in sections if section not in streams]
            if streams:
                timeline = sorted((row for section in streams for row in section["rows"]),
                                  key=lambda row: (row["details"]["created_at"], str(row["id"])), reverse=True)
                sections.append({"title": "Timeline", "page": 1, "more": False, "rows": timeline[:20]})
        if requested and not sections:
            raise NotFound
        return Response({"title": title, "kind": kind, "summary": detail, "sections": sections, "navigation": navigation, "actions": actions})

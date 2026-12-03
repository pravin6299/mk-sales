from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.agencies.models import Membership
from apps.campaigns.models import Campaign
from apps.crm.services import visible_leads
from apps.inbox.services import VIEW, visible
from apps.journey.services import SALES, visible_deals
from apps.procurement.models import Vendor

from .services import available_modules


class WorkspaceSearch(APIView):
    def get(self, request, workspace_id):
        member = get_object_or_404(Membership, agency_id=workspace_id, user=request.user, active=True)
        term = request.query_params.get("q", "").strip()[:80]
        if member.role == Membership.Role.CLIENT or len(term) < 2:
            return Response({"results": []})
        modules = available_modules(workspace_id)
        results = []

        def append(section, kind, rows, key="pk", label="title"):
            results.extend({"section": section, "kind": kind, "id": row[key], "label": row[label]}
                           for row in rows.values(key, label).distinct().order_by(label, key)[:10])

        if "crm" in modules:
            append("profile", "Lead", visible_leads(member).filter(name__icontains=term), label="name")
        if "delivery" in modules:
            staff = Membership.objects.filter(agency_id=workspace_id, active=True, user__username__icontains=term).exclude(role=Membership.Role.CLIENT)
            if not member.allows("journey.change_project"):
                staff = staff.filter(pk=member.pk)
            append("profile", "Employee", staff, label="user__username")
        if "crm" in modules and member.allows(SALES):
            deals = visible_deals(member)
            append("journey", "Deal", deals.filter(Q(title__icontains=term) | Q(lead__name__icontains=term)))
            if "delivery" in modules and member.allows("journey.change_project"):
                append("profile", "Client", deals.filter(project__client__company__icontains=term), key="project__client_id", label="project__client__company")
                append("profile", "Project", deals.filter(project__title__icontains=term), key="project__id", label="project__title")
        if "campaigns" in modules and member.allows("campaigns.change_campaign"):
            append("profile", "Campaign", Campaign.objects.filter(project__deal__lead__agency_id=workspace_id, title__icontains=term))
        if "procurement" in modules and member.allows("procurement.change_purchaseorder"):
            append("profile", "Vendor", Vendor.objects.filter(agency_id=workspace_id, company__icontains=term), label="company")
        if "inbox" in modules and member.allows(VIEW):
            append("inbox", "Conversation", visible(member).filter(title__icontains=term))
        return Response({"results": results})

from zoneinfo import ZoneInfo

from django.contrib.auth import logout
from django.db.models import Count, Q
from django.utils import timezone
from django.middleware.csrf import get_token
from rest_framework import exceptions, permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.agencies.models import Membership

from .models import ModuleEntitlement
from .services import MODULE_DEPENDENCIES, available_modules, set_module_enabled


class CsrfView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        return Response({"csrf_token": get_token(request)})


class SessionView(APIView):
    def get(self, request):
        memberships = Membership.objects.filter(
            user=request.user, active=True,
        ).select_related("agency").order_by("agency__name", "agency_id")
        return Response({
            "user": {"id": request.user.pk, "username": request.user.get_username()},
            "workspaces": [
                {
                    "id": item.agency_id, "name": item.agency.name,
                    "role": item.role, "currency": item.agency.currency,
                    "timezone": item.agency.timezone, "lifecycle": item.agency.lifecycle,
                    "subscription_status": item.agency.subscription_status,
                    "modules": sorted(available_modules(item.agency_id)),
                    "manages_automation": item.allows("flowengine.change_definition"),
                    "manages_journey": item.allows("journey.change_deal"),
                    "manages_delivery": item.allows("journey.change_project"),
                    "views_inbox": item.allows("inbox.view_conversation"),
                    "manages_integrations": item.allows("integrations.change_connection"),
                    "views_reports": item.allows("crm.manage_leads"),
                    "manages_procurement": item.allows("procurement.change_purchaseorder"),
                    "manages_ledger": item.allows("journey.add_invoice"),
                    "manages_costing": item.allows("procurement.change_projectcostplan"),
                    "manages_campaigns": item.allows("campaigns.change_campaign"),
                    "manages_portal": item.allows("portal.change_projectshare"),
                }
                for item in memberships
            ],
        })


class LogoutView(APIView):
    def post(self, request):
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ModuleChange(serializers.Serializer):
    enabled = serializers.BooleanField()
    revision = serializers.IntegerField(min_value=1)


class ModuleView(APIView):
    def patch(self, request, workspace_id, module):
        membership = Membership.objects.filter(
            agency_id=workspace_id, user=request.user, active=True,
        ).first()
        if membership is None or module not in MODULE_DEPENDENCIES:
            raise exceptions.NotFound()
        if not membership.allows("platform_core.change_moduleentitlement"):
            raise exceptions.PermissionDenied()
        serializer = ModuleChange(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            row = set_module_enabled(membership, module, **serializer.validated_data)
        except ModuleEntitlement.DoesNotExist as error:
            raise exceptions.NotFound() from error
        if row is None:
            return Response({"code": "stale_revision"}, status=412)
        return Response({
            "module": row.module, "enabled": row.enabled, "revision": row.revision,
            "effective_modules": sorted(available_modules(workspace_id)),
        })


class WorkspaceUsage(APIView):
    def get(self, request, workspace_id):
        from django.db.models import Sum

        from apps.documents.models import LeadAttachment

        member = Membership.objects.filter(agency_id=workspace_id, user=request.user, active=True).first()
        if not member:
            raise exceptions.NotFound()
        if not member.allows("platform_core.change_moduleentitlement"):
            raise exceptions.PermissionDenied()
        return Response({
            "lifecycle": member.agency.lifecycle, "subscription_status": member.agency.subscription_status,
            "active_members": Membership.objects.filter(agency_id=workspace_id, active=True, user__is_active=True).count(),
            "private_bytes": LeadAttachment.objects.filter(lead__agency_id=workspace_id).aggregate(total=Sum("size", default=0))["total"],
        })


class OverviewView(APIView):
    def get(self, request, workspace_id):
        from apps.crm.models import Lead
        from apps.crm.services import visible_leads

        membership = Membership.objects.filter(
            agency_id=workspace_id, user=request.user, active=True,
        ).first()
        if membership is None:
            raise exceptions.NotFound()
        modules = available_modules(workspace_id)
        if "crm" not in modules or not membership.allows("crm.view_lead"):
            return Response({"lead_metrics": None})
        today = timezone.localdate(timezone=ZoneInfo(membership.agency.timezone))
        metrics = visible_leads(membership).aggregate(
            total=Count("pk"), new=Count("pk", filter=Q(status=Lead.Status.NEW)),
            due=Count("pk", filter=Q(follow_up__lte=today) & ~Q(status=Lead.Status.CLOSED)),
        )
        return Response({"lead_metrics": metrics})

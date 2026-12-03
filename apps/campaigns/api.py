from datetime import date
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.db.models.functions import TruncDate
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.agencies.models import Membership
from apps.documents.models import LeadAttachment
from apps.journey.models import Project
from apps.platform_core.services import require_access

from . import services as svc


class CampaignInput(serializers.Serializer):
    project_id = serializers.UUIDField()
    manager_id = serializers.IntegerField(min_value=1)
    title = serializers.CharField(max_length=120)
    kind = serializers.CharField(max_length=80)
    objective = serializers.CharField(max_length=1000)
    budget = serializers.DecimalField(max_digits=16, decimal_places=2, min_value=Decimal(0))
    starts_on = serializers.DateField()
    ends_on = serializers.DateField()


class ContentInput(serializers.Serializer):
    title = serializers.CharField(max_length=120)
    channel = serializers.CharField(max_length=60)
    deadline = serializers.DateTimeField()
    assignee_id = serializers.IntegerField(min_value=1)


class AssetInput(serializers.Serializer):
    title = serializers.CharField(max_length=120)
    tags = serializers.ListField(child=serializers.CharField(max_length=32), max_length=12, default=list)


class VersionInput(serializers.Serializer):
    asset_id = serializers.UUIDField()
    file_id = serializers.UUIDField()
    revision_note = serializers.CharField(max_length=240, allow_blank=True, default="")


class AdvanceInput(serializers.Serializer):
    item_id = serializers.UUIDField()
    action = serializers.ChoiceField(("review", "approve", "publish"))
    version_id = serializers.UUIDField(required=False)
    deliverable_id = serializers.UUIDField(required=False, allow_null=True)


class MetricInput(serializers.Serializer):
    metric = serializers.CharField(max_length=60)
    observed_on = serializers.DateField()
    value = serializers.DecimalField(max_digits=16, decimal_places=2, min_value=Decimal(0))


def member_for(request, workspace_id):
    member = get_object_or_404(Membership, agency_id=workspace_id, user=request.user, active=True)
    require_access(member, svc.MANAGE, "campaigns")
    return member


COMMANDS = {
    "content": (ContentInput, svc.create_content), "asset": (AssetInput, svc.create_asset),
    "version": (VersionInput, svc.append_version), "advance": (AdvanceInput, svc.advance_content),
    "metric": (MetricInput, svc.record_metric),
}


class CampaignList(APIView):
    def get(self, request, workspace_id):
        member = member_for(request, workspace_id)
        return Response({
            "campaigns": list(svc.scope(member).order_by("-created_at", "id").values("id", "title", "kind")[:100]),
            "projects": list(Project.objects.filter(deal__lead__agency_id=workspace_id).order_by("title").values("id", "title")[:100]),
            "staff": list(Membership.objects.filter(
                agency_id=workspace_id, active=True, user__is_active=True,
            ).exclude(role=Membership.Role.CLIENT).order_by("user__username").values("id", "user__username")[:100]),
        })

    def post(self, request, workspace_id):
        member = member_for(request, workspace_id)
        schema = CampaignInput(data=request.data)
        schema.is_valid(raise_exception=True)
        try:
            row = svc.create_campaign(member, **schema.validated_data)
        except svc.StateConflict as exc:
            return Response({"detail": str(exc)}, status=409)
        return Response({"id": row.pk}, status=201)


class CampaignDetail(APIView):
    def get(self, request, workspace_id, campaign_id):
        member = member_for(request, workspace_id)
        campaign = get_object_or_404(svc.scope(member).select_related("project__client"), pk=campaign_id)
        zone = ZoneInfo(member.agency.timezone)
        content = campaign.content.annotate(local_day=TruncDate("deadline", tzinfo=zone)).order_by("deadline", "id")
        for parameter, operator in (("from", "gte"), ("to", "lte")):
            if bound := request.query_params.get(parameter):
                try:
                    parsed = date.fromisoformat(bound)
                except ValueError as exc:
                    raise serializers.ValidationError({parameter: "Enter an ISO date."}) from exc
                content = content.filter(**{f"local_day__{operator}": parsed})
        term = request.query_params.get("q", "")[:80].strip().casefold()
        tag = request.query_params.get("tag", "")[:32].strip().casefold()
        assets = campaign.assets.prefetch_related("versions__file").order_by("title", "id")[:200]
        return Response({
            "id": campaign.pk, "title": campaign.title, "kind": campaign.kind, "objective": campaign.objective,
            "budget": str(campaign.budget), "currency": campaign.currency,
            "starts_on": campaign.starts_on, "ends_on": campaign.ends_on,
            "client": campaign.project.client.company, "project": campaign.project.title,
            "lead_id": campaign.project.deal.lead_id,
            "content": [
                {"id": row.pk, "title": row.title, "channel": row.channel, "status": row.status,
                 "deadline": row.deadline.astimezone(zone).isoformat()}
                for row in content[:200]
            ],
            "assets": [
                {"id": item.pk, "title": item.title, "tags": item.tags,
                 "versions": [{"id": version.pk, "number": version.number, "file": version.file_id,
                               "filename": version.file.filename, "note": version.revision_note}
                              for version in sorted(item.versions.all(), key=lambda row: -row.number)[:25]
                              if version.file.scan_state == "clean"]}
                for item in assets if (not term or term in item.title.casefold())
                and (not tag or any(value.casefold() == tag for value in item.tags))
            ],
            "uploads": list(LeadAttachment.objects.filter(lead_id=campaign.project.deal.lead_id)
                            .order_by("-created_at").values("id", "filename", "scan_state")[:20]),
            "files": list(LeadAttachment.objects.filter(
                lead_id=campaign.project.deal.lead_id, scan_state="clean",
            ).order_by("-created_at").values("id", "filename")[:100]),
            "deliverables": list(campaign.project.deliverables.filter(review__isnull=False).order_by("-version")
                                 .values("id", "version", "description")[:30]),
            "metrics": list(campaign.observations.order_by("-observed_on", "metric")
                            .values("id", "metric", "observed_on", "value")[:100]),
        })


class CampaignCommand(APIView):
    def post(self, request, workspace_id, campaign_id, command):
        member = member_for(request, workspace_id)
        if command not in COMMANDS:
            return Response(status=404)
        schema_type, handler = COMMANDS[command]
        schema = schema_type(data=request.data)
        schema.is_valid(raise_exception=True)
        try:
            row = handler(member, campaign_id, **schema.validated_data)
        except svc.StateConflict as exc:
            return Response({"detail": str(exc)}, status=409)
        return Response({"id": row.pk})

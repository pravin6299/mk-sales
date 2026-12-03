from django.conf import settings
from django.db.models import F, OuterRef, Q, Subquery
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.agencies.models import Membership
from apps.crm.models import Lead
from apps.crm.services import visible_leads
from apps.integrations.connectors import CredentialUnavailable
from apps.journey.models import Project

from . import services as svc
from .models import ConversationRead


class StartInput(serializers.Serializer):
    title = serializers.CharField(max_length=120)
    channel = serializers.ChoiceField(("manual", "email", "whatsapp"))
    text = serializers.CharField(max_length=2000)


class ThreadInput(serializers.Serializer):
    thread_id = serializers.UUIDField()


class NoteInput(ThreadInput):
    text = serializers.CharField(max_length=2000)


class ReplyInput(NoteInput):
    consent = serializers.BooleanField()


class AssignInput(ThreadInput):
    assignee_id = serializers.IntegerField(min_value=1)
    lead_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    project_id = serializers.UUIDField(required=False, allow_null=True, default=None)


class FollowUpInput(ThreadInput):
    date = serializers.DateField()


COMMANDS = {
    "start": (StartInput, svc.start), "assign": (AssignInput, svc.assign_links),
    "read": (ThreadInput, svc.mark_read), "note": (NoteInput, svc.add_note),
    "reply": (ReplyInput, svc.mock_reply), "follow-up": (FollowUpInput, svc.follow_up),
}


def member_for(request, workspace_id):
    return get_object_or_404(Membership, agency_id=workspace_id, user=request.user, active=True)


class InboxView(APIView):
    def get(self, request, workspace_id):
        member = member_for(request, workspace_id)
        threads = svc.visible(member).select_related("assignee__user", "lead", "project__client")
        receipts = ConversationRead.objects.filter(member=member, conversation_id=OuterRef("pk")).values("read_at")[:1]
        threads = threads.annotate(read_at=Subquery(receipts)).order_by("-last_activity", "id")
        if request.query_params.get("unread") == "1":
            threads = threads.filter(last_inbound__isnull=False).filter(Q(read_at__isnull=True) | Q(last_inbound__gt=F("read_at")))
        detail = None
        if selected := request.query_params.get("thread"):
            key = serializers.UUIDField().run_validation(selected)
            row = get_object_or_404(svc.visible(member).select_related("lead", "project__client"), pk=key)
            detail = {
                "id": row.pk, "title": row.title, "channel": row.channel, "assignee_id": row.assignee_id,
                "lead_id": row.lead_id, "project_id": row.project_id,
                "customer": row.project.client.company if row.project_id else row.lead.name if row.lead_id else None,
                "messages": [
                    {"id": message.pk, "text": message.text, "kind": message.kind, "at": message.created_at,
                     "delivery": message.delivery.status if message.delivery_id else None}
                    for message in row.messages.select_related("delivery").order_by("-created_at", "-id")[:50]
                ],
            }
        manage = member.allows(svc.MANAGE)
        return Response({
            "mock": settings.SANDBOX_COMMUNICATIONS_ENABLED, "manage": manage, "thread": detail,
            "threads": [
                {"id": row.pk, "title": row.title, "channel": row.channel,
                 "unread": bool(row.last_inbound and (not row.read_at or row.last_inbound > row.read_at))}
                for row in threads[:100]
            ],
            "staff": list(Membership.objects.filter(agency_id=workspace_id, active=True)
                          .exclude(role="client").values("id", "user__username")[:100]) if manage else [],
            "leads": list(visible_leads(member).values("id", "name")[:100]) if manage else [],
            "projects": list(Project.objects.filter(deal__lead__agency_id=workspace_id).values("id", "title")[:100]) if manage else [],
        })


class InboxCommand(APIView):
    def post(self, request, workspace_id, command):
        member = member_for(request, workspace_id)
        if command not in COMMANDS:
            return Response(status=404)
        schema_type, handler = COMMANDS[command]
        schema = schema_type(data=request.data)
        schema.is_valid(raise_exception=True)
        try:
            row = handler(member, **schema.validated_data)
        except CredentialUnavailable:
            return Response({"detail": "Mock connector encryption is unavailable."}, status=503)
        except (svc.Conflict, Lead.DoesNotExist) as exc:
            return Response({"detail": str(exc) or "Linked lead unavailable."}, status=409)
        return Response({"id": row.pk})

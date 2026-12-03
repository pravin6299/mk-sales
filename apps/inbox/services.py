from uuid import uuid4

import httpx
from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.agencies.models import Agency, Membership
from apps.crm.services import schedule_follow_up, visible_leads
from apps.integrations.connectors import SandboxConnector, seal
from apps.integrations.models import Connection
from apps.integrations.services import change_consent, dispatch_sandbox, prepare_sandbox_delivery
from apps.journey.models import Project
from apps.platform_core.models import AuditEntry
from apps.platform_core.services import available_modules, require_access

from .models import Conversation, ConversationRead, Message

MANAGE = "inbox.manage_conversations"
VIEW = "inbox.view_conversation"


class Conflict(Exception):
    pass


def visible(member):
    require_access(member, VIEW, "inbox")
    rows = Conversation.objects.filter(agency_id=member.agency_id)
    if not member.allows(MANAGE):
        rows = rows.filter(assignee=member)
    return rows


def lock(member):
    Agency.objects.select_for_update().get(pk=member.agency_id)
    fresh = get_object_or_404(Membership, pk=member.pk, active=True, user__is_active=True)
    require_access(fresh, VIEW, "inbox")
    return fresh


def note_activity(thread, inbound=False):
    if inbound:
        thread.last_inbound = timezone.now()
    thread.save(update_fields=["last_activity", "last_inbound"] if inbound else ["last_activity"])


def intake_website(member, receipt, lead, text):
    if "inbox" not in available_modules(member.agency_id):
        return
    if receipt.connection.agency_id != member.agency_id or lead.agency_id != member.agency_id:
        raise PermissionDenied
    thread = Conversation.objects.create(
        agency_id=member.agency_id, channel="website", title=lead.name,
        lead=lead, assignee=lead.assignee,
    )
    Message.objects.create(
        conversation=thread, kind=Message.Kind.INBOUND, text=text or "Website inquiry received.", intake=receipt,
    )
    note_activity(thread, inbound=True)


@transaction.atomic
def start(member, title, channel, text):
    member = lock(member)
    if channel != "manual" and not settings.SANDBOX_COMMUNICATIONS_ENABLED:
        raise PermissionDenied("Enable mock communications to record test provider messages.")
    thread = Conversation.objects.create(
        agency_id=member.agency_id, title=title, channel=channel, assignee=member,
    )
    Message.objects.create(conversation=thread, actor=member.user, kind=Message.Kind.INBOUND, text=text)
    note_activity(thread, inbound=True)
    return thread


@transaction.atomic
def assign_links(member, thread_id, assignee_id, lead_id, project_id):
    member = lock(member)
    require_access(member, MANAGE, "inbox")
    thread = get_object_or_404(visible(member), pk=thread_id)
    assignee = get_object_or_404(Membership.objects.exclude(role="client"), pk=assignee_id,
                                 agency_id=member.agency_id, active=True, user__is_active=True)
    lead = get_object_or_404(visible_leads(member), pk=lead_id) if lead_id else None
    project = get_object_or_404(Project, pk=project_id, deal__lead__agency_id=member.agency_id) if project_id else None
    if lead and project and project.deal.lead_id != lead.pk:
        raise Conflict("The lead must match the linked project.")
    thread.assignee, thread.lead, thread.project = assignee, lead, project
    thread.save(update_fields=["assignee", "lead", "project", "last_activity"])
    AuditEntry.objects.create(agency_id=member.agency_id, actor=member.user, action="conversation.assigned", subject_id=str(thread.pk))
    return thread


@transaction.atomic
def mark_read(member, thread_id):
    member = lock(member)
    thread = get_object_or_404(visible(member), pk=thread_id)
    return ConversationRead.objects.update_or_create(
        conversation=thread, member=member, defaults={"read_at": timezone.now()},
    )[0]


@transaction.atomic
def add_note(member, thread_id, text):
    member = lock(member)
    thread = get_object_or_404(visible(member), pk=thread_id)
    row = Message.objects.create(conversation=thread, actor=member.user, kind=Message.Kind.NOTE, text=text)
    note_activity(thread)
    return row


def mock_connection(member, channel):
    rows = Connection.objects.filter(agency_id=member.agency_id, service_member=member, provider=channel, enabled=True)
    for row in rows:
        from apps.integrations.connectors import unseal

        if unseal(row).get("sandbox") is True:
            return row
    row = Connection(agency_id=member.agency_id, service_member=member, provider=channel)
    row.sealed_credentials = seal(row, {"sandbox": True})
    row.save()
    return row


@transaction.atomic
def mock_reply(member, thread_id, text, consent):
    member = lock(member)
    if not settings.SANDBOX_COMMUNICATIONS_ENABLED or not consent:
        raise PermissionDenied("The mock channel requires explicit test consent.")
    thread = get_object_or_404(visible(member), pk=thread_id, channel__in=["whatsapp", "email"])
    connection = mock_connection(member, thread.channel)
    change_consent(member, connection.pk, thread.pk, "inbox-reply", True)
    key = str(uuid4())
    row = prepare_sandbox_delivery(member, connection.pk, thread.pk, "inbox-reply", key, {"text": text})
    adapter = SandboxConnector(httpx.MockTransport(lambda request: httpx.Response(200, json={
        "delivery_id": "mock-" + request.headers["Idempotency-Key"],
    })))
    dispatch_sandbox(row.pk, adapter)
    msg = Message.objects.create(conversation=thread, actor=member.user, kind=Message.Kind.OUTBOUND,
                                  text=text, delivery=row)
    note_activity(thread)
    return msg


@transaction.atomic
def follow_up(member, thread_id, date):
    member = lock(member)
    thread = get_object_or_404(visible(member), pk=thread_id)
    lead_id = thread.lead_id or (thread.project.deal.lead_id if thread.project_id else None)
    if not lead_id:
        raise Conflict("Link a lead or project before scheduling a follow-up.")
    return schedule_follow_up(member, lead_id, date)

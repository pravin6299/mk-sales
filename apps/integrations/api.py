import hashlib
import hmac
import json
import re
from datetime import timedelta
from time import time

from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import exceptions
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.agencies.models import Agency
from apps.crm.forms import LeadForm
from apps.crm.services import save_lead
from apps.platform_core.services import require_access

from .connectors import CredentialUnavailable, unseal
from .models import Connection, Receipt

EVENT_ID = re.compile(r"[A-Za-z0-9_.:-]{1,80}")


class WebsiteInquiryView(APIView):
    authentication_classes = []
    permission_classes = []
    provider = Connection.Provider.WEBSITE

    @transaction.atomic
    def post(self, request, connection_id):
        if self.provider != Connection.Provider.WEBSITE and not settings.SANDBOX_COMMUNICATIONS_ENABLED:
            raise exceptions.PermissionDenied()
        timestamp = request.headers.get("X-Webhook-Timestamp", "")
        event_id = request.headers.get("X-Webhook-Event", "")
        signature = request.headers.get("X-Webhook-Signature", "")
        if (
            not EVENT_ID.fullmatch(event_id) or not re.fullmatch(r"[0-9]{1,11}", timestamp)
            or not re.fullmatch(r"[a-f0-9]{64}", signature)
            or abs(time() - int(timestamp)) > 300
        ):
            raise exceptions.PermissionDenied()
        body = request.body
        if len(body) > 8192:
            raise exceptions.ParseError("Inquiry exceeds the supported size limit.")
        connector = get_object_or_404(
            Connection.objects.select_related("service_member__user"), pk=connection_id,
            enabled=True, provider=self.provider,
        )
        try:
            credentials = unseal(connector)
            secret = credentials["webhook_secret"]
            if self.provider != Connection.Provider.WEBSITE and credentials.get("sandbox") is not True:
                raise exceptions.PermissionDenied()
        except (CredentialUnavailable, KeyError):
            return Response({"code": "connector_unavailable"}, status=503)
        expected = hmac.new(
            secret.encode(), f"{timestamp}.{event_id}.".encode() + body, hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(expected, signature):
            raise exceptions.PermissionDenied()
        Agency.objects.select_for_update().get(pk=connector.agency_id)
        connector.refresh_from_db()
        member = connector.service_member
        if not connector.enabled or member.agency_id != connector.agency_id or not member.user.is_active:
            raise exceptions.PermissionDenied()
        require_access(member, "crm.add_lead", "crm")
        digest = hashlib.sha256(body).hexdigest()
        receipts = Receipt.objects.filter(connection=connector)
        previous = receipts.filter(external_id=event_id).first()
        if previous:
            if previous.payload_hash != digest:
                return Response({"code": "event_payload_conflict"}, status=409)
            return Response({"status": previous.status, "lead_id": previous.subject_id})
        if receipts.filter(created_at__gte=timezone.now() - timedelta(minutes=1)).count() >= 60:
            raise exceptions.Throttled(wait=60)
        try:
            payload = json.loads(body)
        except (ValueError, UnicodeDecodeError) as error:
            raise exceptions.ParseError("Invalid inquiry payload.") from error
        if not isinstance(payload, dict) or any(
            not isinstance(payload.get(key, ""), str) for key in ("name", "phone", "email", "message")
        ):
            raise exceptions.ParseError("Inquiry values must be text.")
        form = LeadForm({
            "name": payload.get("name", ""), "phone": payload.get("phone", ""),
            "email": payload.get("email", ""),
            "source": "facebook" if self.provider == Connection.Provider.LEAD_ADS else "website",
        }, membership=member)
        lead_id = None
        lead = None
        if form.is_valid():
            lead = save_lead(member, form)
            lead_id = lead.pk
            status = "accepted"
        elif "duplicate" in {item.code for errors in form.errors.as_data().values() for item in errors}:
            status = "duplicate"
        else:
            status = "invalid"
        receipt = receipts.create(connection=connector, external_id=event_id, payload_hash=digest, status=status, subject_id=lead_id)
        if lead:
            from apps.inbox.services import intake_website

            intake_website(member, receipt, lead, payload.get("message", "")[:2000])
        return Response({"status": status, "lead_id": lead_id}, status=202)


class SandboxLeadAdsView(WebsiteInquiryView):
    provider = Connection.Provider.LEAD_ADS


class SandboxWebhookInquiryView(WebsiteInquiryView):
    provider = Connection.Provider.WEBHOOK

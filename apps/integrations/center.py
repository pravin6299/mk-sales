import secrets

import httpx
from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.agencies.models import Agency, Membership
from apps.platform_core.models import AuditEntry
from apps.platform_core.services import require_access

from .connectors import CredentialUnavailable, SandboxConnector, seal, unseal
from .models import Connection, Consent, Receipt, SandboxDelivery

MANAGE = "integrations.change_connection"
SIGNED_INTAKE = {Connection.Provider.WEBSITE, Connection.Provider.LEAD_ADS, Connection.Provider.WEBHOOK}


def membership(request, workspace_id):
    member = get_object_or_404(Membership, agency_id=workspace_id, user=request.user, active=True)
    require_access(member, MANAGE, "crm")
    return member


def audit(member, row, action):
    AuditEntry.objects.create(agency_id=member.agency_id, actor_id=member.user_id,
                              action=f"integration.{action}", subject_id=str(row.pk))


class ConnectionDraft(serializers.Serializer):
    provider = serializers.ChoiceField(Connection.Provider.choices)
    secret = serializers.CharField(max_length=250, required=False, allow_blank=False, write_only=True)


class IntegrationCenter(APIView):
    def get(self, request, workspace_id):
        membership(request, workspace_id)
        links = Connection.objects.filter(agency_id=workspace_id).order_by("provider", "id")[:100]
        records = []
        for link in links:
            try:
                secret = unseal(link)
                mode = "Sandbox" if link.provider in SIGNED_INTAKE and secret.get("webhook_secret") else "Mock" if secret.get("sandbox") else "Unverified configuration"
            except CredentialUnavailable:
                mode = "Credentials unavailable"
            entry = {"id": link.pk, "provider": link.provider, "enabled": link.enabled, "mode": mode, "label": link.get_provider_display()}
            if not link.enabled:
                entry["mode"] = "Disconnected"
            if link.provider in SIGNED_INTAKE:
                prefix = "website" if link.provider == Connection.Provider.WEBSITE else f"sandbox/{link.provider}"
                entry["endpoint"] = f"/api/v1/integrations/{prefix}/{link.pk}/"
            records.append(entry)
        return Response({
            "can_configure": settings.SANDBOX_COMMUNICATIONS_ENABLED and bool(settings.CONNECTOR_ENCRYPTION_KEY),
            "providers": [{"id": key, "label": name} for key, name in Connection.Provider.choices],
            "connections": records,
            "receipts": list(Receipt.objects.filter(connection__agency_id=workspace_id).order_by("-created_at")
                             .values("external_id", "status", "created_at", "connection__provider")[:40]),
            "deliveries": list(SandboxDelivery.objects.filter(connection__agency_id=workspace_id).order_by("-available_at")
                               .values("id", "status", "attempts", "connection__provider", "available_at")[:40]),
            "consent": {
                "granted": Consent.objects.filter(connection__agency_id=workspace_id, granted=True).count(),
                "revoked": Consent.objects.filter(connection__agency_id=workspace_id, granted=False).count(),
            },
        })

    @transaction.atomic
    def post(self, request, workspace_id):
        member = membership(request, workspace_id)
        if not settings.SANDBOX_COMMUNICATIONS_ENABLED:
            raise PermissionDenied("Enable sandbox communications first.")
        schema = ConnectionDraft(data=request.data)
        schema.is_valid(raise_exception=True)
        Agency.objects.select_for_update().get(pk=workspace_id)
        provider = schema.validated_data["provider"]
        row = Connection(agency_id=workspace_id, provider=provider, service_member=member)
        generated = None
        if provider in SIGNED_INTAKE:
            supplied = schema.validated_data.get("secret")
            if supplied and len(supplied) < 32:
                raise serializers.ValidationError({"secret": "Use at least 32 characters."})
            generated = None if supplied else secrets.token_urlsafe(36)
            settings_map = {"webhook_secret": supplied or generated, "sandbox": True}
        else:
            if schema.validated_data.get("secret"):
                raise serializers.ValidationError("Configure this provider with mock credentials only.")
            settings_map = {"sandbox": True}
        try:
            row.sealed_credentials = seal(row, settings_map)
        except CredentialUnavailable:
            return Response({"detail": "Configure connector encryption first."}, status=503)
        row.save()
        audit(member, row, "configured")
        response = Response({"id": row.pk, "generated_secret": generated}, status=201)
        response["Cache-Control"] = "no-store"
        return response


class ConnectionCommand(APIView):
    @transaction.atomic
    def post(self, request, workspace_id, connection_id, command):
        member = membership(request, workspace_id)
        Agency.objects.select_for_update().get(pk=workspace_id)
        row = get_object_or_404(Connection, pk=connection_id, agency_id=workspace_id)
        if command == "disable":
            row.enabled = False
            row.save(update_fields=["enabled"])
            audit(member, row, "disabled")
            return Response(status=204)
        if command == "revoke-consent":
            Consent.objects.filter(connection=row, granted=True).update(granted=False)
            audit(member, row, "consent_revoked")
            return Response(status=204)
        if command != "test":
            return Response(status=404)
        if not row.enabled:
            return Response({"detail": "Connection disabled."}, status=409)
        try:
            credentials = unseal(row)
        except CredentialUnavailable:
            return Response({"detail": "Credentials unavailable."}, status=503)
        if row.provider in SIGNED_INTAKE and credentials.get("webhook_secret"):
            audit(member, row, "signing_configuration_tested")
            return Response({"status": "Signing secret available. Use a signed fixture to test receipt processing."})
        if not settings.SANDBOX_COMMUNICATIONS_ENABLED or not credentials.get("sandbox"):
            return Response({"detail": "Only mock transport is available here."}, status=409)
        adapter = SandboxConnector(httpx.MockTransport(lambda request: httpx.Response(
            200, json={"delivery_id": "integration-local-probe"},
        )))
        adapter.deliver({"fixture": "connection-test"}, idempotency_key=f"probe-{row.pk}")
        audit(member, row, "mock_tested")
        return Response({"status": "Mock transport test passed. No external request was sent."})

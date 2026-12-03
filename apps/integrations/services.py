import json
from datetime import timedelta

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone
from httpx import HTTPStatusError

from apps.agencies.models import Agency, Membership
from apps.platform_core.models import AuditEntry
from apps.platform_core.services import require_access

from .connectors import SandboxConnector, TemporaryProviderFailure, credential_cipher
from .models import Connection, Consent, SandboxDelivery


@transaction.atomic
def change_consent(member, connection_id, subject_id, purpose, granted):
    Agency.objects.select_for_update().get(pk=member.agency_id)
    member = Membership.objects.get(pk=member.pk)
    require_access(member, "integrations.change_consent")
    connection = Connection.objects.get(pk=connection_id, agency_id=member.agency_id)
    consent, _ = Consent.objects.update_or_create(
        connection=connection, subject_id=subject_id, purpose=purpose, defaults={"granted": granted},
    )
    AuditEntry.objects.create(
        agency_id=member.agency_id, actor_id=member.user_id, action="connector.consent_changed",
        subject_id=str(consent.pk), details={"granted": granted},
    )
    return consent


@transaction.atomic
def prepare_sandbox_delivery(member, connection_id, subject_id, purpose, key, payload):
    Agency.objects.select_for_update().get(pk=member.agency_id)
    member = Membership.objects.get(pk=member.pk)
    require_access(member, "integrations.add_sandboxdelivery")
    connection = Connection.objects.get(pk=connection_id, agency_id=member.agency_id, enabled=True)
    if not Consent.objects.filter(
        connection=connection, subject_id=subject_id, purpose=purpose, granted=True,
    ).exists():
        raise PermissionDenied("Consent is required.")
    encoded = json.dumps(payload, sort_keys=True).encode()
    if len(encoded) > 8192:
        raise ValueError("Sandbox payload exceeds the supported size limit.")
    cipher = credential_cipher()
    row, created = SandboxDelivery.objects.get_or_create(
        connection=connection, key=key,
        defaults={
            "subject_id": subject_id, "purpose": purpose, "available_at": timezone.now(),
            "sealed_payload": cipher.encrypt(encoded),
        },
    )
    if not created and (
        row.subject_id != subject_id or row.purpose != purpose or cipher.decrypt(row.sealed_payload) != encoded
    ):
        raise ValueError("Sandbox delivery key conflicts with an existing payload.")
    return row


@transaction.atomic
def dispatch_sandbox(delivery_id, adapter):
    if type(adapter) is not SandboxConnector:
        raise TypeError("Only mock transport can dispatch from the sandbox.")
    agency_id = SandboxDelivery.objects.values_list("connection__agency_id", flat=True).get(pk=delivery_id)
    Agency.objects.select_for_update().get(pk=agency_id)
    row = SandboxDelivery.objects.select_related("connection").get(pk=delivery_id)
    now = timezone.now()
    if row.status != "pending" or row.available_at > now:
        return row
    granted = Consent.objects.filter(
        connection=row.connection, subject_id=row.subject_id, purpose=row.purpose, granted=True,
    ).exists()
    if not granted or not row.connection.enabled:
        row.status = "cancelled"
        row.save(update_fields=["status"])
        return row
    if SandboxDelivery.objects.filter(
        connection=row.connection, status="delivered", available_at__gte=now - timedelta(minutes=1),
    ).count() >= 60:
        row.available_at = now + timedelta(minutes=1)
        row.save(update_fields=["available_at"])
        return row
    row.attempts += 1
    row.available_at = now
    payload = json.loads(credential_cipher().decrypt(row.sealed_payload))
    try:
        row.provider_id = adapter.deliver(payload, idempotency_key=row.key)[:120]
    except TemporaryProviderFailure:
        if row.attempts >= 5:
            row.status = "failed"
        else:
            row.available_at += timedelta(seconds=15 * 2 ** (row.attempts - 1))
    except (HTTPStatusError, ValueError, KeyError, TypeError):
        row.status = "failed"
    else:
        row.status = "delivered"
    row.save(update_fields=["attempts", "available_at", "provider_id", "status"])
    return row

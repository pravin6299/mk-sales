import json
from collections.abc import Mapping
from typing import Protocol

import httpx
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings


class Connector(Protocol):
    def deliver(self, payload: Mapping, *, idempotency_key: str) -> str: ...


class TemporaryProviderFailure(Exception):
    pass


class CredentialUnavailable(Exception):
    pass


def credential_cipher():
    try:
        return Fernet(settings.CONNECTOR_ENCRYPTION_KEY)
    except (TypeError, ValueError) as error:
        raise CredentialUnavailable("Connector encryption key is unavailable.") from error


def seal(connection, credentials):
    data = {"connection": str(connection.pk), "agency": str(connection.agency_id), "credentials": credentials}
    return credential_cipher().encrypt(json.dumps(data).encode())


def unseal(connection):
    try:
        data = json.loads(credential_cipher().decrypt(connection.sealed_credentials))
    except (InvalidToken, ValueError) as error:
        raise CredentialUnavailable("Connector credentials are unavailable.") from error
    if data["connection"] != str(connection.pk) or data["agency"] != str(connection.agency_id):
        raise CredentialUnavailable("Connector credentials do not match this workspace.")
    return data["credentials"]


class SandboxConnector:
    """HTTPX transport-backed test adapter. No live transport is accepted."""

    def __init__(self, transport: httpx.MockTransport):
        if not isinstance(transport, httpx.MockTransport):
            raise TypeError("A local mock transport is required.")
        self.transport = transport

    def deliver(self, payload, *, idempotency_key):
        try:
            with httpx.Client(transport=self.transport, timeout=5, follow_redirects=False) as client:
                response = client.post(
                    "https://provider.example.test/deliver", json=payload,
                    headers={"Idempotency-Key": idempotency_key},
                )
        except httpx.TransportError as error:
            raise TemporaryProviderFailure("provider_unavailable") from error
        if response.status_code in (408, 429) or response.status_code >= 500:
            raise TemporaryProviderFailure("provider_unavailable")
        response.raise_for_status()
        return response.json()["delivery_id"]

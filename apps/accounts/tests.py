from time import time
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.urls import reverse

from .models import FederatedIdentity


@override_settings(
    OIDC_DISCOVERY_URL="https://issuer.example.test/.well-known/openid-configuration",
    OIDC_ISSUER="https://issuer.example.test",
    OIDC_MFA_ACR="mfa",
)
class OidcTests(TestCase):
    def test_callback_rejects_wrong_issuer_and_unverified_email(self):
        claims = {
            "iss": "https://unknown.example.test", "sub": "owner",
            "email": "owner@example.test", "email_verified": True, "acr": "mfa", "auth_time": int(time()),
        }
        with patch("apps.accounts.oidc.oauth.identity.authorize_access_token",
                   return_value={"userinfo": claims}):
            self.assertEqual(self.client.get(reverse("oidc_callback")).status_code, 403)
            claims.update(iss="https://issuer.example.test", email_verified=False)
            self.assertEqual(self.client.get(reverse("oidc_callback")).status_code, 403)
            claims.update(email_verified=True, acr="password")
            self.assertEqual(self.client.get(reverse("oidc_callback")).status_code, 403)
        self.assertEqual(FederatedIdentity.objects.count(), 0)

    def test_callback_maps_verified_subject_to_one_local_account(self):
        claims = {
            "iss": "https://issuer.example.test", "sub": "owner",
            "email": "owner@example.test", "email_verified": True, "acr": "mfa", "auth_time": int(time()),
        }
        with patch("apps.accounts.oidc.oauth.identity.authorize_access_token",
                   return_value={"userinfo": claims}):
            self.assertEqual(self.client.get(reverse("oidc_callback")).status_code, 302)
            self.assertEqual(self.client.get(reverse("oidc_callback")).status_code, 302)
        identity = FederatedIdentity.objects.get()
        self.assertEqual(self.client.session["federated_identity_id"], identity.pk)
        self.assertFalse(identity.user.has_usable_password())

    def test_expired_database_session_cannot_read_session_api(self):
        from datetime import timedelta

        from django.contrib.sessions.models import Session
        from django.utils import timezone

        claims = {
            "iss": "https://issuer.example.test", "sub": "expiring-session-owner",
            "email": "owner@example.test", "email_verified": True, "acr": "mfa", "auth_time": int(time()),
        }
        with patch("apps.accounts.oidc.oauth.identity.authorize_access_token",
                   return_value={"userinfo": claims}):
            self.assertEqual(self.client.get(reverse("oidc_callback")).status_code, 302)
        session_id = self.client.cookies["sessionid"].value
        self.assertEqual(self.client.get(reverse("api_session")).status_code, 200)
        Session.objects.filter(session_key=session_id).update(expire_date=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.client.get(reverse("api_session")).status_code, 401)

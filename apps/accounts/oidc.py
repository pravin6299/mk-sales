from time import time
from uuid import uuid4

from authlib.integrations.base_client import OAuthError
from authlib.integrations.django_client import OAuth
from django.conf import settings
from requests import RequestException
from django.contrib.auth import login
from django.db import IntegrityError, transaction
from django.http import HttpResponse, HttpResponseForbidden
from django.shortcuts import redirect
from django.views.decorators.http import require_GET
from joserfc.errors import JoseError

from .models import FederatedIdentity, User

oauth = OAuth()
oauth.register(
    name="identity",
    client_id=settings.OIDC_CLIENT_ID,
    client_secret=settings.OIDC_CLIENT_SECRET,
    server_metadata_url=settings.OIDC_DISCOVERY_URL,
    client_kwargs={"scope": "openid email", "code_challenge_method": "S256"},
)


@require_GET
def start(request):
    if not settings.OIDC_DISCOVERY_URL:
        return HttpResponse("Identity provider is unavailable.", status=503)
    try:
        return oauth.identity.authorize_redirect(
            request, settings.OIDC_REDIRECT_URI, acr_values=settings.OIDC_MFA_ACR, max_age=300,
        )
    except (OAuthError, RequestException):
        return HttpResponse("Identity provider is unavailable.", status=503)


@transaction.atomic
def identity_for_claims(claims):
    identity = FederatedIdentity.objects.filter(
        issuer=claims["iss"], subject=claims["sub"],
    ).select_related("user").first()
    if identity is None:
        user = User.objects.create_user(username=f"user-{uuid4().hex}")
        identity = FederatedIdentity.objects.create(
            user=user, issuer=claims["iss"], subject=claims["sub"], verified_email=claims["email"],
        )
    elif identity.verified_email != claims["email"]:
        identity.verified_email = claims["email"]
        identity.save(update_fields=["verified_email"])
    return identity


@require_GET
def callback(request):
    if not settings.OIDC_DISCOVERY_URL:
        return HttpResponse("Identity provider is unavailable.", status=503)
    try:
        token = oauth.identity.authorize_access_token(request)
    except RequestException:
        return HttpResponse("Identity provider is unavailable.", status=503)
    except (OAuthError, JoseError):
        return HttpResponseForbidden("Sign-in could not be verified.")
    claims = token.get("userinfo") or {}
    auth_time = claims.get("auth_time")
    if (
        claims.get("iss") != settings.OIDC_ISSUER
        or claims.get("acr") != settings.OIDC_MFA_ACR
        or claims.get("email_verified") is not True
        or type(auth_time) is not int
        or not -30 <= time() - auth_time <= 330
        or not isinstance(claims.get("sub"), str)
        or not 0 < len(claims["sub"]) <= 255
        or not isinstance(claims.get("email"), str)
        or not 0 < len(claims["email"]) <= 254
    ):
        return HttpResponseForbidden("Verified identity and MFA are required.")
    try:
        identity = identity_for_claims(claims)
    except IntegrityError:
        identity = FederatedIdentity.objects.filter(
            issuer=claims["iss"], subject=claims["sub"], verified_email=claims["email"],
        ).select_related("user").first()
        if identity is None:
            return HttpResponse("Please restart sign-in.", status=409)
    if not identity.user.is_active:
        return HttpResponseForbidden("Account is unavailable.")
    login(request, identity.user, backend="django.contrib.auth.backends.ModelBackend")
    request.session["federated_identity_id"] = identity.pk
    request.session["oidc_signed_in_at"] = min(int(time()), auth_time)
    return redirect("invitation_confirm" if request.session.get("invitation_digest") else "dashboard")

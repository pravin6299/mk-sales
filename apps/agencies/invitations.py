import hashlib

from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods

from apps.accounts.models import FederatedIdentity
from apps.platform_core.models import AuditEntry

from apps.portal.services import grant_invitation, scope_for_invitation

from .models import Agency, Invitation, Membership


@require_GET
def open_invitation(request, token):
    request.session["invitation_digest"] = hashlib.sha256(token.encode()).hexdigest()
    response = redirect("invitation_confirm" if request.user.is_authenticated else "oidc_start")
    response["Referrer-Policy"] = "no-referrer"
    return response


@login_required
@require_http_methods(["GET", "POST"])
def confirm_invitation(request):
    identity = FederatedIdentity.objects.filter(
        pk=request.session.get("federated_identity_id"), user=request.user,
    ).first()
    if identity is None:
        return redirect("oidc_start")
    digest = request.session.get("invitation_digest")
    if not digest:
        raise Http404
    if request.method == "GET":
        return render(request, "accept_invitation.html")
    invite_agency = get_object_or_404(Invitation.objects.only("agency_id"), digest=digest).agency_id
    with transaction.atomic():
        Agency.objects.select_for_update().get(pk=invite_agency)
        invite = get_object_or_404(Invitation.objects.select_for_update(), digest=digest)
        if invite.email.casefold() != identity.verified_email.casefold():
            return HttpResponseForbidden("Invitation is unavailable.")
        client_invite = invite.role == Membership.Role.CLIENT
        scope = scope_for_invitation(invite) if client_invite else None
        if invite.revoked_at or invite.expires_at <= timezone.now() or (client_invite and scope is None):
            return HttpResponseForbidden("Invitation is unavailable.")
        if invite.redeemed_at:
            if invite.redeemed_by_id != identity.user_id or not Membership.objects.filter(
                agency_id=invite.agency_id, user_id=identity.user_id, active=True, role=invite.role,
            ).exists():
                return HttpResponseForbidden("Invitation is unavailable.")
        else:
            membership, _ = Membership.objects.get_or_create(
                agency_id=invite.agency_id, user_id=identity.user_id,
                defaults={"role": invite.role},
            )
            if not membership.active or membership.role != invite.role:
                return HttpResponseForbidden("Invitation is unavailable.")
            if scope:
                grant_invitation(scope, membership)
            invite.redeemed_at = timezone.now()
            invite.redeemed_by_id = identity.user_id
            invite.save(update_fields=["redeemed_at", "redeemed_by"])
            AuditEntry.objects.create(
                agency_id=invite.agency_id, actor_id=identity.user_id,
                action="invitation.accepted", subject_id=str(invite.pk),
            )
    request.session["agency_id"] = str(invite.agency_id)
    request.session.pop("invitation_digest", None)
    return redirect("/workspace-app/" if client_invite else "dashboard")

import hashlib
import secrets
from datetime import timedelta
from time import time

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone
from rest_framework import exceptions, serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import FederatedIdentity
from apps.platform_core.models import AuditEntry

from .models import Agency, Invitation, Membership


class StaffInviteInput(serializers.Serializer):
    email = serializers.EmailField()
    role = serializers.ChoiceField([
        Membership.Role.MANAGER, Membership.Role.SALES, Membership.Role.TEAM, Membership.Role.FINANCE,
    ])


class StaffInviteView(APIView):
    @transaction.atomic
    def post(self, request, workspace_id):
        membership = get_object_or_404(
            Membership, agency_id=workspace_id, user=request.user, active=True,
        )
        Agency.objects.select_for_update().get(pk=workspace_id)
        membership.refresh_from_db()
        recent_auth = 0 <= time() - request.session.get("oidc_signed_in_at", 0) <= 300
        if not recent_auth or not membership.allows("agencies.add_invitation") or not FederatedIdentity.objects.filter(
            pk=request.session.get("federated_identity_id"), user=request.user,
        ).exists():
            raise exceptions.PermissionDenied()
        serializer = StaffInviteInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]
        role = serializer.validated_data["role"]
        now = timezone.now()
        Invitation.objects.filter(
            agency_id=workspace_id, email__iexact=email, revoked_at__isnull=True,
            redeemed_at__isnull=True, expires_at__gt=now,
        ).exclude(role=Membership.Role.OWNER).update(revoked_at=now)
        token = secrets.token_urlsafe(32)
        invite = Invitation.objects.create(
            agency_id=workspace_id, email=email, role=role,
            digest=hashlib.sha256(token.encode()).hexdigest(), expires_at=now + timedelta(hours=24),
        )
        AuditEntry.objects.create(
            agency_id=workspace_id, actor=request.user, action="invitation.issued",
            subject_id=str(invite.pk), details={"role": role},
        )
        response = Response({
            "id": invite.pk, "expires_at": invite.expires_at,
            "path": reverse("invitation_open", args=[token]),
        }, status=201)
        response["Cache-Control"] = "no-store"
        return response

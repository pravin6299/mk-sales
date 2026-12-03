import hashlib
import secrets
from datetime import timedelta

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone

from apps.agencies.models import Agency, Invitation, Membership
from apps.documents.models import LeadAttachment
from apps.journey.models import Deliverable, Project
from apps.platform_core.models import AuditEntry
from apps.platform_core.services import available_modules, record_domain_change, require_access

from .models import AccessGrant, ClientNotice, Decision, InvitationScope, ProjectShare, Review

MANAGE = "portal.change_projectshare"


class ReviewConflict(Exception):
    pass


def workspace_lock(member):
    Agency.objects.select_for_update().get(pk=member.agency_id)
    return get_object_or_404(Membership, pk=member.pk, active=True, user__is_active=True)


def staff_project(member, project_id):
    require_access(member, MANAGE, "portal")
    return get_object_or_404(Project, pk=project_id, deal__lead__agency_id=member.agency_id)


def client_shares(member):
    if member.role != Membership.Role.CLIENT or not member.active or "portal" not in available_modules(member.agency_id):
        return ProjectShare.objects.none()
    return ProjectShare.objects.filter(
        accessgrant__member=member, accessgrant__active=True, published=True,
        project__deal__lead__agency_id=member.agency_id,
    )


@transaction.atomic
def invite_client(member, project_id, email):
    member = workspace_lock(member)
    project = staff_project(member, project_id)
    share, _ = ProjectShare.objects.get_or_create(project=project)
    now = timezone.now()
    Invitation.objects.filter(
        invitationscope__share=share, email__iexact=email, redeemed_at__isnull=True, revoked_at__isnull=True,
    ).update(revoked_at=now)
    token = secrets.token_urlsafe(32)
    invite = Invitation.objects.create(
        agency_id=member.agency_id, email=email, role=Membership.Role.CLIENT,
        digest=hashlib.sha256(token.encode()).hexdigest(), expires_at=now + timedelta(hours=24),
    )
    InvitationScope.objects.create(invitation=invite, share=share)
    AuditEntry.objects.create(
        agency_id=member.agency_id, actor_id=member.user_id,
        action="portal.invitation.issued", subject_id=str(share.pk),
    )
    return reverse("invitation_open", args=[token])


def scope_for_invitation(invite):
    scope = InvitationScope.objects.filter(
        invitation=invite, share__project__deal__lead__agency_id=invite.agency_id,
    ).first()
    if scope and "portal" in available_modules(invite.agency_id):
        return scope
    return None


def grant_invitation(scope, member):
    if scope.invitation.agency_id != member.agency_id or member.role != Membership.Role.CLIENT:
        raise PermissionDenied
    grant, _ = AccessGrant.objects.get_or_create(share=scope.share, member=member)
    if not grant.active:
        raise PermissionDenied
    ClientNotice.objects.bulk_create([
        ClientNotice(share=scope.share, member=member, review=review)
        for review in Review.objects.filter(share=scope.share)
    ], ignore_conflicts=True)


@transaction.atomic
def share_review(member, project_id, deliverable_id, attachment_id):
    member = workspace_lock(member)
    project = staff_project(member, project_id)
    deliverable = get_object_or_404(Deliverable, pk=deliverable_id, project=project)
    attachment = None
    if attachment_id:
        attachment = get_object_or_404(
            LeadAttachment, pk=attachment_id, lead_id=project.deal.lead_id,
            scan_state=LeadAttachment.ScanState.CLEAN,
        )
    share, _ = ProjectShare.objects.get_or_create(project=project)
    review, created = Review.objects.get_or_create(
        deliverable=deliverable, share=share, defaults={"attachment": attachment},
    )
    if review.attachment_id != attachment_id:
        raise ReviewConflict("Create a new deliverable version to change the preview file.")
    if created:
        ClientNotice.objects.bulk_create([
            ClientNotice(share=share, member_id=member_id, review=review)
            for member_id in AccessGrant.objects.filter(
                share=share, active=True, member__agency_id=member.agency_id,
                member__role=Membership.Role.CLIENT, member__active=True,
            ).values_list("member_id", flat=True)
        ])
        record_domain_change(
            agency_id=member.agency_id, actor_id=member.user_id, event_type="portal.review.shared",
            subject_id=review.pk, aggregate_version=1,
        )
    return review


@transaction.atomic
def decide(member, share_id, review_id, choice, comment):
    member = workspace_lock(member)
    share = get_object_or_404(client_shares(member), pk=share_id)
    review = get_object_or_404(Review, pk=review_id, share=share, deliverable__project_id=share.project_id)
    deliverable = review.deliverable
    existing = Decision.objects.filter(review=review).first()
    if existing:
        if (existing.actor_id, existing.choice, existing.comment) == (member.user_id, choice, comment):
            return existing
        raise ReviewConflict("This version already has a client decision.")
    if deliverable.accepted_at or Deliverable.objects.filter(
        project=share.project, version__gt=deliverable.version,
    ).exists():
        raise ReviewConflict("This version is closed or superseded.")
    decision = Decision.objects.create(review=review, actor_id=member.user_id, choice=choice, comment=comment)
    if choice == Decision.Choice.APPROVED:
        deliverable.accepted_at = timezone.now()
        deliverable.accepted_by_id = member.user_id
        deliverable.evidence = "Client portal approval"
        deliverable.save(update_fields=["accepted_at", "accepted_by", "evidence"])
    from apps.flowengine.services import cancel_pending

    cancel_pending(member.agency_id, "approval.pending", [deliverable.pk], "client_decided")
    cancel_pending(member.agency_id, "portal.review.shared", [review.pk], "client_decided")
    record_domain_change(
        agency_id=member.agency_id, actor_id=member.user_id, event_type=f"portal.review.{choice}",
        subject_id=review.pk, aggregate_version=1,
    )
    return decision


@transaction.atomic
def submit_ticket(member, share_id, reference, subject, message):
    from .models import SupportTicket

    member = workspace_lock(member)
    share = get_object_or_404(client_shares(member), pk=share_id)
    ticket, created = SupportTicket.objects.get_or_create(
        share=share, requester=member, reference=reference, defaults={"subject": subject, "message": message},
    )
    if (ticket.subject, ticket.message) != (subject, message):
        raise ReviewConflict("This ticket reference already has different content.")
    if created:
        record_domain_change(agency_id=member.agency_id, actor_id=member.user_id,
                             event_type="portal.ticket.opened", subject_id=ticket.pk, aggregate_version=1,
                             data={"project_id": str(share.project_id)})
    return ticket


@transaction.atomic
def resolve_ticket(member, project_id, ticket_id, reply):
    from .models import SupportTicket

    member = workspace_lock(member)
    project = staff_project(member, project_id)
    ticket = get_object_or_404(SupportTicket, pk=ticket_id, share__project=project, requester__agency_id=member.agency_id)
    if ticket.resolved_at:
        if ticket.reply != reply:
            raise ReviewConflict("This ticket already has a reply.")
        return ticket
    ticket.reply = reply
    ticket.resolved_by = member
    ticket.resolved_at = timezone.now()
    ticket.save(update_fields=["reply", "resolved_by", "resolved_at"])
    record_domain_change(agency_id=member.agency_id, actor_id=member.user_id,
                         event_type="portal.ticket.resolved", subject_id=ticket.pk, aggregate_version=2,
                         data={"project_id": str(project.pk)})
    return ticket

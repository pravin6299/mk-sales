from django.core.files.storage import storages
from django.db import transaction
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.agencies.models import Membership
from apps.documents.models import LeadAttachment
from apps.journey.models import Invoice
from apps.journey.ledger import totals as invoice_totals
from apps.platform_core.models import AuditEntry
from apps.platform_core.services import available_modules, record_domain_change

from .models import AccessGrant, ClientNotice, Comment, Contract, Decision, Milestone, ProjectShare, Review, SupportTicket
from .services import ReviewConflict, client_shares, decide, invite_client, share_review, staff_project, workspace_lock


def member_for(request, workspace_id):
    return get_object_or_404(
        Membership, agency_id=workspace_id, user=request.user, active=True, user__is_active=True,
    )


def review_data(review):
    decision = getattr(review, "decision", None)
    return {
        "id": review.pk, "version": review.deliverable.version, "title": review.deliverable.description,
        "shared_at": review.shared_at, "file": bool(review.attachment_id),
        "preview": bool(review.attachment_id and review.attachment.content_type in {"image/png", "image/jpeg"}),
        "closed": review.deliverable.accepted_at is not None,
        "decision": {"choice": decision.choice, "comment": decision.comment, "at": decision.created_at} if decision else None,
        "comments": list(review.messages.order_by("-created_at", "-id").values("text", "from_client", "created_at")[:30]),
    }


class ClientProjects(APIView):
    def get(self, request, workspace_id):
        member = member_for(request, workspace_id)
        return Response({
            "projects": [{"id": row.pk, "title": row.project.title, "client": row.project.client.company}
                         for row in client_shares(member).select_related("project__client")[:100]],
        })


class ClientProject(APIView):
    def get(self, request, workspace_id, share_id):
        member = member_for(request, workspace_id)
        share = get_object_or_404(client_shares(member).select_related("project__client__quotation"), pk=share_id)
        project = share.project
        quote = project.client.quotation if share.show_quote else None
        invoice = Invoice.objects.filter(project=project, recurring_on__isnull=True).first() if share.show_billing and "finance" in available_modules(workspace_id) else None
        reviews = list(Review.objects.filter(
            share=share, deliverable__project=project,
        ).select_related("deliverable", "decision", "attachment").order_by("-deliverable__version")[:30])
        milestones = list(Milestone.objects.filter(share=share).order_by("due_on", "id").values("id", "title", "due_on", "completed"))
        notices = ClientNotice.objects.filter(share=share, member=member, review__share=share)
        return Response({
            "title": project.title, "client": project.client.company,
            "progress": {"total": len(milestones), "completed": sum(item["completed"] for item in milestones)},
            "milestones": milestones,
            "quote": {"number": quote.number, "description": quote.description, "amount": str(quote.amount),
                      "currency": quote.currency, "expires_on": quote.expires_on} if quote else None,
            "contracts": list(Contract.objects.filter(share=share).order_by("-shared_at").values("title", "summary", "renewal_on")[:50]),
            "invoice": client_invoice(invoice) if invoice else None,
            "monthly_invoices": [
                client_invoice(row)
                for row in Invoice.objects.filter(project=project, recurring_on__isnull=False).order_by("-recurring_on")[:30]
            ] if invoice else [],
            "reviews": [review_data(row) for row in reviews],
            "unread": notices.filter(read_at__isnull=True).count(),
            "tickets": support_tickets(SupportTicket.objects.filter(share=share, requester=member)),
        })


def client_invoice(row):
    totals = invoice_totals(row)
    return {"number": row.number, "amount": str(row.amount), "currency": row.currency,
            "balance": f'{totals["balance"]:.2f}', "due_on": row.due_on,
            "refunded": f'{totals["refunded"]:.2f}',
            "credits": list(row.credits.values("number", "amount", "cancellation")[:30]),
            "payments": list(row.payments.order_by("received_at").values("reference", "amount", "received_at"))}


class DecisionInput(serializers.Serializer):
    choice = serializers.ChoiceField(Decision.Choice.choices)
    comment = serializers.CharField(max_length=1000, allow_blank=True, default="")

    def validate(self, data):
        if data["choice"] != Decision.Choice.APPROVED and not data["comment"]:
            raise serializers.ValidationError({"comment": "Explain what needs to change."})
        return data


class ClientDecision(APIView):
    def post(self, request, workspace_id, share_id, review_id):
        member = member_for(request, workspace_id)
        serializer = DecisionInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            row = decide(member, share_id, review_id, **serializer.validated_data)
        except ReviewConflict as error:
            return Response({"detail": str(error)}, status=409)
        return Response({"id": row.pk, "choice": row.choice})


class ClientFile(APIView):
    def get(self, request, workspace_id, share_id, review_id):
        member = member_for(request, workspace_id)
        share = get_object_or_404(client_shares(member), pk=share_id)
        review = get_object_or_404(Review.objects.select_related("attachment", "share__project__deal"), pk=review_id,
                                   share=share, deliverable__project_id=share.project_id,
                                   attachment__scan_state=LeadAttachment.ScanState.CLEAN,
                                   attachment__lead_id=share.project.deal.lead_id)
        item = review.attachment
        preview = request.query_params.get("preview") == "1"
        inline = preview and item.content_type in {"image/png", "image/jpeg"}
        response = FileResponse(storages["private"].open(item.storage_key, "rb"),
                                content_type=item.content_type, filename=item.filename, as_attachment=not inline)
        response["Cache-Control"] = "private, no-store"
        response["Content-Security-Policy"] = "default-src 'none'; sandbox"
        return response


class TextInput(serializers.Serializer):
    text = serializers.CharField(max_length=1000)


class ClientComment(APIView):
    @transaction.atomic
    def post(self, request, workspace_id, share_id, review_id):
        member = workspace_lock(member_for(request, workspace_id))
        share = get_object_or_404(client_shares(member), pk=share_id)
        review = get_object_or_404(Review, pk=review_id, share=share, deliverable__project_id=share.project_id)
        serializer = TextInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        row = Comment.objects.create(review=review, actor=member.user, from_client=True, **serializer.validated_data)
        return Response({"id": row.pk}, status=201)


class ClientMarkRead(APIView):
    @transaction.atomic
    def post(self, request, workspace_id, share_id):
        member = workspace_lock(member_for(request, workspace_id))
        share = get_object_or_404(client_shares(member), pk=share_id)
        ClientNotice.objects.filter(share=share, member=member, read_at__isnull=True).update(read_at=timezone.now())
        return Response(status=204)


class ShareInput(serializers.Serializer):
    published = serializers.BooleanField()
    show_quote = serializers.BooleanField()
    show_billing = serializers.BooleanField()


class InviteInput(serializers.Serializer):
    email = serializers.EmailField()


class ReviewInput(serializers.Serializer):
    deliverable_id = serializers.UUIDField()
    attachment_id = serializers.UUIDField(required=False, allow_null=True, default=None)


class MilestoneInput(serializers.Serializer):
    title = serializers.CharField(max_length=120)
    due_on = serializers.DateField()


class ContractInput(serializers.Serializer):
    title = serializers.CharField(max_length=120)
    summary = serializers.CharField(max_length=2000)
    renewal_on = serializers.DateField(required=False, allow_null=True, default=None)


class StaffPortal(APIView):
    def get(self, request, workspace_id, project_id):
        member = member_for(request, workspace_id)
        project = staff_project(member, project_id)
        share = ProjectShare.objects.filter(project=project).first()
        return Response({
            "tickets": support_tickets(SupportTicket.objects.filter(share=share, requester__agency_id=workspace_id)) if share else [],
            "published": share.published if share else False,
            "show_quote": share.show_quote if share else False,
            "show_billing": share.show_billing if share else False,
            "deliverables": list(project.deliverables.order_by("-version").values("id", "version", "description")[:50]),
            "attachments": list(LeadAttachment.objects.filter(
                lead_id=project.deal.lead_id, scan_state=LeadAttachment.ScanState.CLEAN,
            ).values("id", "filename")[:50]),
            "milestones": list(Milestone.objects.filter(share=share).values("id", "title", "completed")) if share else [],
            "grants": list(AccessGrant.objects.filter(share=share, member__agency_id=workspace_id)
                           .values("id", "active", "member__user__federatedidentity__verified_email")) if share else [],
            "reviews": [review_data(row) for row in Review.objects.filter(share=share).select_related("deliverable", "decision", "attachment")] if share else [],
        })


class StaffPortalCommand(APIView):
    @transaction.atomic
    def post(self, request, workspace_id, project_id, command):
        member = workspace_lock(member_for(request, workspace_id))
        project = staff_project(member, project_id)
        if command == "invite":
            fields = InviteInput(data=request.data)
            fields.is_valid(raise_exception=True)
            response = Response({"path": invite_client(member, project.pk, **fields.validated_data)}, status=201)
            response["Cache-Control"] = "no-store"
            return response
        if command == "review":
            fields = ReviewInput(data=request.data)
            fields.is_valid(raise_exception=True)
            try:
                review = share_review(member, project.pk, **fields.validated_data)
            except ReviewConflict as exc:
                return Response({"detail": str(exc)}, status=409)
            return Response({"id": review.pk}, status=201)
        share, _ = ProjectShare.objects.get_or_create(project=project)
        if command == "publish":
            fields = ShareInput(data=request.data)
            fields.is_valid(raise_exception=True)
            for field, value in fields.validated_data.items():
                setattr(share, field, value)
            share.save(update_fields=list(fields.validated_data))
            row = share
        elif command in {"milestone", "contract"}:
            schema, model = (MilestoneInput, Milestone) if command == "milestone" else (ContractInput, Contract)
            fields = schema(data=request.data)
            fields.is_valid(raise_exception=True)
            row = model.objects.create(share=share, **fields.validated_data)
            if command == "contract" and row.renewal_on:
                record_domain_change(
                    agency_id=workspace_id, actor_id=member.user_id, event_type="contract.renewal_due",
                    subject_id=row.pk, aggregate_version=1, data={"due_on": row.renewal_on.isoformat()},
                )
        else:
            return Response(status=404)
        AuditEntry.objects.create(agency_id=workspace_id, actor=member.user, action=f"portal.{command}", subject_id=str(row.pk))
        return Response({"id": row.pk})


class StaffPortalItem(APIView):
    @transaction.atomic
    def post(self, request, workspace_id, project_id, item_id, command):
        member = workspace_lock(member_for(request, workspace_id))
        project = staff_project(member, project_id)
        share = get_object_or_404(ProjectShare, project=project)
        if command == "complete":
            row = get_object_or_404(Milestone, share=share, pk=item_id)
            row.completed = True
            row.save(update_fields=["completed"])
        elif command == "revoke":
            row = get_object_or_404(AccessGrant, share=share, pk=item_id, member__agency_id=workspace_id)
            row.active = False
            row.save(update_fields=["active"])
        elif command == "comment":
            review = get_object_or_404(Review, share=share, pk=item_id, deliverable__project=project)
            fields = TextInput(data=request.data)
            fields.is_valid(raise_exception=True)
            row = Comment.objects.create(review=review, actor=member.user, from_client=False, **fields.validated_data)
        else:
            return Response(status=404)
        AuditEntry.objects.create(agency_id=workspace_id, actor=member.user, action=f"portal.{command}", subject_id=str(row.pk))
        return Response({"id": row.pk})


class SupportTicketInput(serializers.Serializer):
    reference = serializers.UUIDField()
    subject = serializers.CharField(max_length=120)
    message = serializers.CharField(max_length=2000)


class SupportReplyInput(serializers.Serializer):
    reply = serializers.CharField(max_length=2000)


def support_tickets(rows):
    return list(rows.order_by("-created_at", "id").values("id", "subject", "message", "reply", "resolved_at")[:50])


class ClientTicket(APIView):
    def post(self, request, workspace_id, share_id):
        from .services import submit_ticket

        member = member_for(request, workspace_id)
        payload = SupportTicketInput(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            ticket = submit_ticket(member, share_id, **payload.validated_data)
        except ReviewConflict as error:
            return Response({"detail": str(error)}, status=409)
        return Response({"id": ticket.pk})


class StaffTicket(APIView):
    def post(self, request, workspace_id, project_id, ticket_id):
        from .services import resolve_ticket

        member = member_for(request, workspace_id)
        payload = SupportReplyInput(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            ticket = resolve_ticket(member, project_id, ticket_id, **payload.validated_data)
        except ReviewConflict as error:
            return Response({"detail": str(error)}, status=409)
        return Response({"id": ticket.pk})

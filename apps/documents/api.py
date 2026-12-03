from django.core.exceptions import ValidationError
from django.core.files.storage import storages
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from rest_framework import exceptions
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.agencies.models import Membership
from apps.crm.services import visible_leads

from .models import LeadAttachment
from .services import attach_lead_file


class LeadAttachmentsView(APIView):
    parser_classes = [MultiPartParser]

    def post(self, request, workspace_id, lead_id):
        membership = get_object_or_404(
            Membership, agency_id=workspace_id, user=request.user, active=True,
        )
        upload = request.FILES.get("file")
        if not upload:
            raise exceptions.ValidationError({"file": "Choose a file."})
        try:
            attachment = attach_lead_file(membership, lead_id, upload)
        except ValidationError as error:
            raise exceptions.ValidationError({"file": error.messages}) from error
        except LeadAttachment.DoesNotExist as error:
            raise exceptions.NotFound() from error
        return Response({"id": attachment.pk, "scan_state": attachment.scan_state}, status=201)


class LeadAttachmentDownloadView(APIView):
    def get(self, request, workspace_id, lead_id, attachment_id):
        membership = get_object_or_404(
            Membership, agency_id=workspace_id, user=request.user, active=True,
        )
        lead = get_object_or_404(visible_leads(membership), pk=lead_id)
        attachment = get_object_or_404(
            LeadAttachment, pk=attachment_id, lead=lead, scan_state=LeadAttachment.ScanState.CLEAN,
        )
        answer = FileResponse(
            storages["private"].open(attachment.storage_key, "rb"),
            filename=attachment.filename, content_type=attachment.content_type, as_attachment=True,
        )
        answer["Cache-Control"] = "private, no-store"
        return answer

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.agencies.models import Agency, Membership
from apps.journey.models import Client
from apps.journey.services import DELIVERY, visible_deals
from apps.platform_core.models import AuditEntry
from apps.platform_core.services import require_access

from .forms import LeadForm
from .services import archive_visible_lead, save_lead, visible_leads


def membership(request, workspace_id):
    return get_object_or_404(Membership, agency_id=workspace_id, user=request.user, active=True)


def lead_form_data(form):
    fields = form.fields
    values = {key: form.initial.get(key) for key in fields}
    return {"values": values, "choices": {key: tuple(fields[key].choices) for key in ("status", "source")},
            "assignees": [{"id": item.pk, "name": item.user.get_full_name() or item.user.get_username()}
                          for item in fields["assignee"].queryset] if "assignee" in fields else None}


class LeadEditor(APIView):
    def get(self, request, workspace_id, lead_id):
        member = membership(request, workspace_id)
        require_access(member, "crm.change_lead", "crm")
        lead = get_object_or_404(visible_leads(member), pk=lead_id)
        return Response(lead_form_data(LeadForm(membership=member, instance=lead)))

    @transaction.atomic
    def put(self, request, workspace_id, lead_id):
        membership(request, workspace_id)
        Agency.objects.select_for_update().get(pk=workspace_id)
        member = membership(request, workspace_id)
        require_access(member, "crm.change_lead", "crm")
        lead = get_object_or_404(visible_leads(member), pk=lead_id)
        form = LeadForm(request.data, membership=member, instance=lead)
        if not form.is_valid():
            raise serializers.ValidationError(form.errors.get_json_data())
        lead = save_lead(member, form)
        if form.changed_data:
            AuditEntry.objects.create(agency_id=workspace_id, actor_id=request.user.pk,
                                      action="lead.details.updated", subject_id=str(lead.pk),
                                      details={"fields": form.changed_data})
        return Response({"id": lead.pk})


class LeadArchive(APIView):
    @transaction.atomic
    def post(self, request, workspace_id, lead_id):
        membership(request, workspace_id)
        Agency.objects.select_for_update().get(pk=workspace_id)
        member = membership(request, workspace_id)
        require_access(member, "crm.manage_leads", "crm")
        lead = get_object_or_404(visible_leads(member), pk=lead_id)
        if hasattr(lead, "deal"):
            return Response({"detail": "A lead with a deal must retain its commercial history."}, status=409)
        if not archive_visible_lead(member, lead_id):
            return Response(status=404)
        return Response(status=204)


class ClientInput(serializers.Serializer):
    company = serializers.CharField(max_length=120)
    contact_email = serializers.EmailField(allow_blank=True)


class ClientEditor(APIView):
    def record(self, member, client_id):
        require_access(member, DELIVERY, "delivery")
        return get_object_or_404(Client.objects.filter(project__deal__in=visible_deals(member)).distinct(), pk=client_id)

    def get(self, request, workspace_id, client_id):
        row = self.record(membership(request, workspace_id), client_id)
        return Response({"company": row.company, "contact_email": row.contact_email})

    @transaction.atomic
    def put(self, request, workspace_id, client_id):
        membership(request, workspace_id)
        Agency.objects.select_for_update().get(pk=workspace_id)
        member = membership(request, workspace_id)
        row = self.record(member, client_id)
        serializer = ClientInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        if any(getattr(row, field) != value for field, value in serializer.validated_data.items()):
            for field, value in serializer.validated_data.items():
                setattr(row, field, value)
            row.save(update_fields=["company", "contact_email"])
            AuditEntry.objects.create(agency_id=workspace_id, actor_id=request.user.pk,
                                      action="client.details.updated", subject_id=str(row.pk))
        return Response({"id": row.pk})

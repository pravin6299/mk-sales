"""Run in an isolated disposable database and storage namespace."""
from django.contrib.auth import get_user_model
from django.core.files.storage import storages
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework.test import APIClient

from apps.agencies.models import Agency, Membership
from apps.crm.models import Lead
from apps.documents.models import LeadAttachment
from apps.documents.services import scan_attachment
from apps.platform_core.models import ModuleEntitlement

user_model = get_user_model()
agency = Agency.objects.create(name="Scanner smoke")
owner = user_model.objects.create_user(username="scanner-owner")
Membership.objects.create(agency=agency, user=owner, role="owner")
ModuleEntitlement.objects.create(agency=agency, module="crm", enabled=True, allocated=True)
other = user_model.objects.create_user(username="scanner-outsider")
Membership.objects.create(agency=Agency.objects.create(name="Other scanner studio"), user=other, role="owner")
lead = Lead.objects.create(agency=agency, name="Smoke file", phone="202-555-0138", normalized_phone="2025550138")

client = APIClient()
client.force_login(owner)
upload_url = reverse("api_lead_attachments", args=[agency.pk, lead.pk])

for payload, outcome in (
    (b"%PDF-1.4\nclean fixture body", "clean"),
    (b"%PDF-1.4\nAgencyFlowClamFixtureMarker", "blocked"),
):
    uploaded = client.post(upload_url, {
        "file": SimpleUploadedFile("fixture.pdf", payload, content_type="application/pdf"),
    }, format="multipart")
    assert uploaded.status_code == 201, uploaded.content
    attachment = LeadAttachment.objects.get(pk=uploaded.json()["id"])
    download = reverse("api_lead_attachment", args=[agency.pk, lead.pk, attachment.pk])
    assert storages["private"].exists(attachment.storage_key)
    assert client.get(download).status_code == 404
    assert scan_attachment(attachment.pk) == outcome
    response = client.get(download)
    if outcome == "clean":
        assert response.status_code == 200
        assert b"".join(response.streaming_content) == payload
    else:
        assert response.status_code == 404
    client.force_login(other)
    assert client.get(download).status_code == 404
    client.force_login(owner)
print("Storage/scanner smoke passed: clean download, blocked signature, and cross-workspace denial.")

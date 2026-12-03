from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.agencies.models import Agency, Membership
from apps.crm.models import Lead
from apps.platform_core.models import ModuleEntitlement

from .models import LeadAttachment
from .services import scan_attachment


class PrivateAttachmentTests(TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.enterContext(self.settings(STORAGES={
            "private": {
                "BACKEND": "django.core.files.storage.FileSystemStorage",
                "OPTIONS": {"location": root.name},
            },
        }))
        user = get_user_model()
        self.owner = user.objects.create_user("attachment-owner")
        self.outsider = user.objects.create_user("attachment-outsider")
        self.agency = Agency.objects.create(name="MK Publicity Demo")
        other = Agency.objects.create(name="Sample Creative Studio")
        Membership.objects.create(user=self.owner, agency=self.agency, role="owner")
        Membership.objects.create(user=self.outsider, agency=other, role="owner")
        ModuleEntitlement.objects.create(agency=self.agency, module="crm", allocated=True, enabled=True)
        self.lead = Lead.objects.create(
            agency=self.agency, name="Attachment lead", phone="202-555-0143",
            normalized_phone="2025550143",
        )
        self.api = APIClient()
        self.api.force_login(self.owner)
        self.url = reverse("api_lead_attachments", args=[self.agency.pk, self.lead.pk])

    def upload(self, data):
        return self.api.post(self.url, {
            "file": SimpleUploadedFile("brief.pdf", data, content_type="application/pdf"),
        }, format="multipart")

    def test_invalid_format_is_rejected(self):
        self.assertEqual(self.upload(b"invalid file").status_code, 400)
        self.assertEqual(LeadAttachment.objects.count(), 0)

    def test_quarantine_and_workspace_permissions(self):
        self.assertEqual(self.upload(b"%PDF-1.4\nfictional brief").status_code, 201)
        attachment = LeadAttachment.objects.get()
        url = reverse("api_lead_attachment", args=[self.agency.pk, self.lead.pk, attachment.pk])
        self.assertEqual(self.api.get(url).status_code, 404)
        with self.settings(PRIVATE_SCAN_EXECUTABLE="sandbox-clamscan"), patch(
            "apps.documents.services.subprocess.run", return_value=SimpleNamespace(returncode=0),
        ):
            self.assertEqual(scan_attachment(attachment.pk), LeadAttachment.ScanState.CLEAN)
        response = self.api.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response["Content-Disposition"].startswith("attachment"))
        self.assertEqual(b"".join(response.streaming_content), b"%PDF-1.4\nfictional brief")
        self.api.force_login(self.outsider)
        self.assertEqual(self.api.get(url).status_code, 404)
        self.assertEqual(self.upload(b"%PDF-1.4\nprivate").status_code, 404)

import shutil
import subprocess
import tempfile
import uuid
from pathlib import PurePath

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.storage import storages
from django.db import transaction

from apps.agencies.models import Agency, Membership
from apps.crm.services import visible_leads
from apps.platform_core.models import AuditEntry
from apps.platform_core.services import require_access

from .models import LeadAttachment

MAX_UPLOAD_BYTES = 8 * 1024 * 1024
SIGNATURES = {
    "application/pdf": b"%PDF-",
    "image/png": b"\x89PNG\r\n\x1a\n",
    "image/jpeg": b"\xff\xd8\xff",
}


def attach_lead_file(membership, lead_id, upload):
    require_access(membership, "crm.change_lead", "crm")
    if not visible_leads(membership).filter(pk=lead_id).exists():
        raise LeadAttachment.DoesNotExist
    signature = SIGNATURES.get(upload.content_type)
    if not signature or not 0 < upload.size <= MAX_UPLOAD_BYTES:
        raise ValidationError("Upload a PDF, PNG or JPEG file up to 8 MB.")
    matches = upload.read(len(signature)) == signature
    upload.seek(0)
    if not matches:
        raise ValidationError("File content does not match the selected format.")
    storage = storages["private"]
    key = storage.save(f"leads/{membership.agency_id}/{uuid.uuid4().hex}", upload)
    try:
        with transaction.atomic():
            Agency.objects.select_for_update().get(pk=membership.agency_id)
            membership = Membership.objects.get(pk=membership.pk)
            require_access(membership, "crm.change_lead", "crm")
            if not visible_leads(membership).filter(pk=lead_id).exists():
                raise LeadAttachment.DoesNotExist
            attachment = LeadAttachment.objects.create(
                lead_id=lead_id, uploaded_by_id=membership.user_id, storage_key=key,
                filename=PurePath(upload.name).name[:160], content_type=upload.content_type,
                size=upload.size,
            )
            AuditEntry.objects.create(
                agency_id=membership.agency_id, actor_id=membership.user_id,
                action="attachment.uploaded", subject_id=str(attachment.pk),
            )
    except Exception:
        storage.delete(key)
        raise
    return attachment


def scan_attachment(attachment_id):
    attachment = LeadAttachment.objects.get(pk=attachment_id)
    if attachment.scan_state != LeadAttachment.ScanState.QUARANTINED:
        return attachment.scan_state
    if not settings.PRIVATE_SCAN_EXECUTABLE:
        raise RuntimeError("Configure a ClamAV scanner before releasing attachments.")
    with tempfile.NamedTemporaryFile() as candidate:
        with storages["private"].open(attachment.storage_key, "rb") as source:
            shutil.copyfileobj(source, candidate)
        candidate.flush()
        result = subprocess.run(
            [settings.PRIVATE_SCAN_EXECUTABLE, "--no-summary", candidate.name],
            capture_output=True, timeout=30, check=False,
        )
    states = {0: LeadAttachment.ScanState.CLEAN, 1: LeadAttachment.ScanState.BLOCKED}
    if result.returncode not in states:
        raise RuntimeError("Scanner could not verify the attachment.")
    state = states[result.returncode]
    LeadAttachment.objects.filter(
        pk=attachment.pk, scan_state=LeadAttachment.ScanState.QUARANTINED,
    ).update(scan_state=state)
    return state

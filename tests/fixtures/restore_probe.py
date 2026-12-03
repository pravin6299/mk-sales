"""Django shell probe for disposable PostgreSQL and private S3 restore rehearsals."""
import hashlib
import json
import os
from datetime import timedelta
from pathlib import Path

from django.core.files.storage import storages
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.crm.models import Lead
from apps.crm.services import visible_leads
from apps.documents.models import LeadAttachment
from apps.flowengine.models import Execution
from apps.flowengine.services import save_definition, set_enabled
from apps.platform_core.tasks import deliver_lead_created
from apps.agencies.models import Membership

backup = Path(os.environ["RESTORE_REHEARSAL_DIR"])
owner = Membership.objects.get(agency__name="MK Publicity Demo", role="owner")
outsider = Membership.objects.get(agency__name="Sample Creative Studio", role="owner")
storage = storages["private"]

if os.environ["RESTORE_REHEARSAL_PHASE"] == "backup":
    rule = save_definition(owner, name="Restore probe", action="lead.assign", condition={},
                           parameters={"assignee": owner.pk}, delay_seconds=3600)
    set_enabled(owner, rule.pk, True)
    browser = APIClient()
    browser.force_login(owner.user)
    assert browser.post(reverse("lead_create"), {
        "name": "Restore probe lead", "phone": "202-555-0195", "source": "website",
    }).status_code == 302
    lead = Lead.objects.get(name="Restore probe lead")
    from apps.platform_core.models import OutboxEvent

    deliver_lead_created.run(OutboxEvent.objects.get(subject_id=lead.pk, type="lead.created").pk)
    assets = []
    for entry in LeadAttachment.objects.order_by("pk"):
        with storage.open(entry.storage_key, "rb") as source:
            content = source.read()
        (backup / str(entry.pk)).write_bytes(content)
        assets.append([str(entry.pk), hashlib.sha256(content).hexdigest(), entry.scan_state])
    state = Execution.objects.get(event__subject_id=lead.pk)
    manifest = {
        "assets": assets, "lead": str(lead.pk), "execution": str(state.pk),
        "available_at": state.available_at.isoformat(), "lead_count": Lead.objects.count(),
    }
    (backup / "manifest.json").write_text(json.dumps(manifest))
else:
    from django.core.files.base import ContentFile

    manifest = json.loads((backup / "manifest.json").read_text())
    lead = visible_leads(owner).get(pk=manifest["lead"])
    assert not visible_leads(outsider).filter(pk=lead.pk).exists()
    assert Lead.objects.count() == manifest["lead_count"]
    state = Execution.objects.get(pk=manifest["execution"], event__agency=owner.agency)
    assert state.status == Execution.Status.PENDING and state.available_at.isoformat() == manifest["available_at"]
    assert state.available_at > timezone.now() - timedelta(hours=1)
    browser = APIClient()
    for attachment_id, digest, scan_state in manifest["assets"]:
        entry = LeadAttachment.objects.select_related("lead").get(pk=attachment_id)
        content = (backup / attachment_id).read_bytes()
        assert hashlib.sha256(content).hexdigest() == digest
        assert storage.save(entry.storage_key, ContentFile(content)) == entry.storage_key
        assert entry.scan_state == scan_state
        member = Membership.objects.get(agency=entry.lead.agency, role="owner")
        url = reverse("api_lead_attachment", args=[entry.lead.agency_id, entry.lead_id, entry.pk])
        browser.force_login(member.user)
        response = browser.get(url)
        if scan_state == LeadAttachment.ScanState.CLEAN:
            assert response.status_code == 200
            assert hashlib.sha256(b"".join(response.streaming_content)).hexdigest() == digest
        else:
            assert response.status_code == 404
        browser.force_login(outsider.user)
        assert browser.get(url).status_code == 404
    print("Restored PostgreSQL identities, tenant scope, pending automation timing and private file checksums.")

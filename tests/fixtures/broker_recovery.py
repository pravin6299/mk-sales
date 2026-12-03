"""Use only with a disposable broker and a freshly seeded test database."""
import os
from datetime import timedelta
from time import perf_counter, sleep

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.agencies.models import Membership
from apps.crm.models import Lead
from apps.flowengine.models import Execution
from apps.flowengine.services import save_definition, set_enabled
from apps.flowengine.tasks import run_due
from apps.notifications.models import Notification
from apps.platform_core.models import ConsumerReceipt, OutboxEvent
from apps.platform_core.tasks import publish_pending

phase = os.environ["BROKER_SMOKE_PHASE"]
timed = os.getenv("BROKER_SMOKE_TIMINGS") == "1"
start = perf_counter()
if phase == "prepare":
    owner = Membership.objects.get(agency__name="MK Publicity Demo", role="owner")
    sales = Membership.objects.create(
        agency=owner.agency, user=get_user_model().objects.create(username="broker-recovery-sales"), role="sales",
    )
    definition = save_definition(
        owner, name="Worker restart rule", action="lead.assign", condition={},
        parameters={"assignee": sales.pk}, delay_seconds=2 if timed else 0,
    )
    set_enabled(owner, definition.pk, True)
    browser = APIClient()
    browser.force_login(owner.user)
    response = browser.post(reverse("lead_create"), {
        "name": "Recovery inquiry", "source": "website", "phone": "202-555-0181",
    })
    assert response.status_code == 302
    lead = Lead.objects.get(name="Recovery inquiry")
    OutboxEvent.objects.filter(type="lead.created", subject_id=lead.pk).update(
        published_at=timezone.now() - timedelta(minutes=6),
    )
elif phase == "initial":
    publish_pending.delay()
    for _ in range(30):
        if ConsumerReceipt.objects.filter(consumer="notifications.lead_created").count() == 10:
            break
        sleep(1)
    assert ConsumerReceipt.objects.filter(consumer="notifications.lead_created").count() == 10
    assert ConsumerReceipt.objects.filter(consumer="flowengine", event__type="lead.created").count() == 10
    assert Notification.objects.count() == 10
    if timed:
        print(f"Ten lead events acknowledged in {perf_counter() - start:.2f} s at 1 s polling resolution.")
else:
    publish_pending.delay()
    lead = Lead.objects.get(name="Recovery inquiry")
    for _ in range(30):
        if Execution.objects.filter(event__subject_id=lead.pk).exists():
            run_due.delay()
        lead.refresh_from_db()
        if lead.assignee_id:
            break
        sleep(1)
    assert lead.assignee.user.username == "broker-recovery-sales"
    execution = Execution.objects.get(event__subject_id=lead.pk)
    assert execution.status == Execution.Status.SUCCEEDED
    assert Notification.objects.count() == 11
    print("Worker restart and stale publication recovered with one workflow execution.")
    if timed:
        lag = (timezone.now() - execution.available_at).total_seconds()
        print(f"Restart probe completed in {perf_counter() - start:.2f} s, observed {lag:.2f} s after its scheduled due time.")

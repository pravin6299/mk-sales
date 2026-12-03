from zoneinfo import ZoneInfo

from celery import shared_task
from django.utils import timezone

from apps.agencies.models import Agency
from apps.platform_core.models import OutboxEvent
from apps.platform_core.services import available_modules

from .models import Definition


@shared_task
def generate_periodic_events():
    candidates = Definition.objects.filter(enabled=True, version__trigger__in=("workspace.daily", "workspace.weekly"))
    for agency in Agency.objects.filter(pk__in=candidates.values("agency_id")).iterator():
        if "automation" not in available_modules(agency.pk):
            continue
        local = timezone.localtime(timezone=ZoneInfo(agency.timezone))
        if local.hour < 8:
            continue
        enabled = set(candidates.filter(agency=agency).values_list("version__trigger", flat=True))
        if local.weekday() != 0:
            enabled.discard("workspace.weekly")
        for kind in enabled:
            OutboxEvent.objects.get_or_create(
                agency=agency, type=kind, subject_id=agency.pk, aggregate_version=local.date().toordinal(),
                defaults={"data": {"period_end": local.date().isoformat()}},
            )

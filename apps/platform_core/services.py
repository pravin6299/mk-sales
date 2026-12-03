from django.core.exceptions import PermissionDenied
from django.db import transaction

from apps.agencies.models import Agency, Membership

from .models import AuditEntry, ModuleEntitlement, OutboxEvent

MODULE_DEPENDENCIES = {
    "crm": (),
    "delivery": ("crm",),
    "finance": (),
    "procurement": ("finance",),
    "costing": ("delivery", "finance"),
    "automation": ("crm",),
    "visual_automation": ("automation",),
    "campaigns": ("delivery",),
    "portal": ("crm", "delivery"),
    "inbox": ("crm",),
    "outdoor": ("campaigns",),
}


def available_modules(agency_id):
    eligible = set(ModuleEntitlement.objects.filter(
        agency_id=agency_id, allocated=True, enabled=True, agency__lifecycle=Agency.Lifecycle.ACTIVE,
        agency__subscription_status__in=[Agency.Subscription.TRIAL, Agency.Subscription.ACTIVE],
    ).values_list("module", flat=True))
    effective = set()
    for module, dependencies in MODULE_DEPENDENCIES.items():
        if module in eligible and effective.issuperset(dependencies):
            effective.add(module)
    return effective


def require_access(membership, permission, module=None):
    if membership is None or not membership.allows(permission):
        raise PermissionDenied
    if module and module not in available_modules(membership.agency_id):
        raise PermissionDenied


@transaction.atomic
def set_module_enabled(membership, module, enabled, revision):
    Agency.objects.select_for_update().get(pk=membership.agency_id)
    actor = Membership.objects.get(pk=membership.pk)
    require_access(actor, "platform_core.change_moduleentitlement")
    entitlement = ModuleEntitlement.objects.get(agency_id=actor.agency_id, module=module)
    if entitlement.revision != revision:
        return None
    if enabled and not entitlement.allocated:
        raise PermissionDenied
    if entitlement.enabled == enabled:
        return entitlement
    entitlement.enabled = enabled
    entitlement.revision += 1
    entitlement.save(update_fields=["enabled", "revision"])
    if not enabled:
        from apps.flowengine.services import cancel_unavailable_modules

        cancel_unavailable_modules(actor.agency_id)
    AuditEntry.objects.create(
        agency_id=actor.agency_id, actor_id=actor.user_id, action="module.changed",
        subject_id=module, details={"enabled": enabled, "revision": entitlement.revision},
    )
    return entitlement


def record_domain_change(
    *, agency_id, actor_id, event_type, subject_id, aggregate_version, data=None,
):
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError("Domain changes must be recorded inside a database transaction.")
    event = OutboxEvent.objects.create(
        agency_id=agency_id, actor_id=actor_id, type=event_type,
        subject_id=subject_id, aggregate_version=aggregate_version, data=data or {},
    )
    AuditEntry.objects.create(
        agency_id=agency_id, actor_id=actor_id, action=event_type,
        subject_id=str(subject_id), details={"event_id": str(event.pk)},
    )
    return event

import logging
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db import OperationalError, connection, transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.agencies.models import Agency, Membership
from apps.platform_core.models import AuditEntry, ConsumerReceipt
from apps.platform_core.services import available_modules, require_access

from .models import Definition, Execution, Step, Version, WorkspacePause
from .registry import actions, condition_matches, triggers

CONSUMER = "flowengine"
MANAGE = "flowengine.change_definition"
MAX_ATTEMPTS = 5
logger = logging.getLogger(__name__)


def can_run(agency_id, trigger):
    return {"automation", trigger.module}.issubset(available_modules(agency_id))


def audit(membership, operation, subject_id):
    AuditEntry.objects.create(
        agency_id=membership.agency_id, actor_id=membership.user_id,
        action=operation, subject_id=str(subject_id),
    )


@transaction.atomic
def save_definition(membership, *, name, action, condition, parameters, delay_seconds, definition_id=None, graph=None):
    Agency.objects.select_for_update().get(pk=membership.agency_id)
    membership = Membership.objects.get(pk=membership.pk)
    require_access(membership, MANAGE, "automation")
    definition = (
        Definition.objects.select_related("version").get(pk=definition_id, agency_id=membership.agency_id)
        if definition_id else Definition.objects.create(agency_id=membership.agency_id, name=name)
    )
    version = Version.objects.create(
        definition=definition, number=definition.version.number + 1 if definition.version_id else 1,
        trigger=actions[action].trigger, condition=condition, action=action,
        parameters=parameters, delay_seconds=delay_seconds, graph=graph or {},
    )
    definition.name = name
    definition.version = version
    if definition.enabled:
        definition.enabled_at = timezone.now()
    definition.save(update_fields=["name", "version", "enabled_at"])
    Execution.objects.filter(version__definition=definition, status__in=[Execution.Status.PENDING, Execution.Status.WAITING]).update(
        status=Execution.Status.CANCELLED, error="version_replaced",
    )
    audit(membership, "automation.saved", definition.pk)
    return definition


@transaction.atomic
def set_enabled(membership, definition_id, enabled):
    Agency.objects.select_for_update().get(pk=membership.agency_id)
    membership = Membership.objects.get(pk=membership.pk)
    require_access(membership, MANAGE, "automation")
    definition = Definition.objects.get(pk=definition_id, agency_id=membership.agency_id)
    if enabled and not definition.version_id:
        from django.core.exceptions import PermissionDenied

        raise PermissionDenied
    if definition.enabled != enabled:
        definition.enabled = enabled
        definition.enabled_at = timezone.now() if enabled else None
        definition.save(update_fields=["enabled", "enabled_at"])
        if not enabled:
            Execution.objects.filter(version__definition=definition, status__in=[Execution.Status.PENDING, Execution.Status.WAITING]).update(
                status=Execution.Status.CANCELLED, error="definition_disabled",
            )
        audit(membership, "automation.enabled" if enabled else "automation.disabled", definition.pk)
    return definition


@transaction.atomic
def receive_event(event):
    workspace = Agency.objects.select_for_update().get(pk=event.agency_id)
    _, created = ConsumerReceipt.objects.get_or_create(event=event, consumer=CONSUMER)
    if not created or event.data.get("origin") == "flowengine":
        return
    control = WorkspacePause.objects.filter(agency=workspace).first()
    if control and (control.paused_at or (control.resumed_at and event.occurred_at <= control.resumed_at)):
        return
    eligible = [
        key for key, trigger in triggers.items()
        if (trigger.event_type, trigger.schema_version) == (event.type, event.schema_version)
        and can_run(event.agency_id, trigger)
    ]
    for definition in Definition.objects.select_related("version").filter(
        agency_id=event.agency_id, enabled=True, enabled_at__lte=event.occurred_at,
        version__trigger__in=eligible,
    ):
        version = definition.version
        clock = triggers[version.trigger].schedule_field
        due = event.occurred_at
        if clock:
            value = event.data.get(clock)
            if not value:
                continue
            try:
                if clock == "due_at":
                    local_due = parse_datetime(value)
                    if not local_due or timezone.is_naive(local_due):
                        continue
                else:
                    date_value = date.fromisoformat(value)
                    local_due = datetime.combine(date_value, time(9), ZoneInfo(workspace.timezone))
            except (TypeError, ValueError):
                continue
            due = max(due, local_due)
        due += timedelta(seconds=version.delay_seconds)
        matches = condition_matches(version.condition, event.data)
        program = []
        if version.graph:
            from .graph import program_for

            if not visual_enabled(event.agency_id):
                continue
            program = program_for(version.graph, event.data)
            matches = bool(program)
        Execution.objects.get_or_create(
            version=version, event=event,
            defaults={
                "status": Execution.Status.PENDING if matches else Execution.Status.SKIPPED,
                "available_at": due, "deadline_at": due + timedelta(hours=24), "program": program,
            },
        )


@transaction.atomic
def execute_due(execution_id):
    reference = Execution.objects.filter(pk=execution_id).values_list("event__agency_id", flat=True).first()
    if reference is None:
        return
    Agency.objects.select_for_update().get(pk=reference)
    execution = Execution.objects.select_related("event", "version__definition").get(pk=execution_id)
    now = timezone.now()
    if execution.status == Execution.Status.WAITING:
        if execution.deadline_at <= now:
            execution.status, execution.error = Execution.Status.DEAD, "approval_expired"
            persist_attempt(execution)
        return
    if execution.status != Execution.Status.PENDING or execution.available_at > now:
        return
    version = execution.version
    definition = version.definition
    trigger = triggers.get(version.trigger)
    paused = WorkspacePause.objects.filter(agency_id=reference, paused_at__isnull=False).exists()
    node = execution.program[execution.cursor] if execution.program and execution.cursor < len(execution.program) else None
    key = node["config"]["key"] if node and node["type"] == "action" else version.action
    action = actions.get(key)
    if (
        paused or reference != definition.agency_id or not definition.enabled
        or definition.version_id != version.pk or trigger is None or action is None
        or not can_run(reference, trigger) or (version.graph and not visual_enabled(reference))
    ):
        execution.status, execution.error = Execution.Status.CANCELLED, "rule_unavailable"
    elif execution.deadline_at <= now:
        execution.status, execution.error = Execution.Status.DEAD, "deadline_exceeded"
    elif node and node["type"] == "delay":
        execution.cursor += 1
        execution.available_at = now + timedelta(seconds=node["config"]["seconds"])
        execution.deadline_at = execution.available_at + timedelta(hours=24)
        execution.error = "delayed"
    elif node and node["type"] == "approval":
        execution.status, execution.error = Execution.Status.WAITING, "human_approval"
    else:
        try:
            with transaction.atomic():
                if connection.vendor == "postgresql":
                    with connection.cursor() as cursor:
                        cursor.execute("SELECT set_config('statement_timeout', '5000', true)")
                changed = action.execute(execution.event, node["config"]["parameters"] if node else version.parameters)
        except OperationalError:
            execution.retries += 1
            execution.error = "temporary_action_failure"
            if execution.retries >= MAX_ATTEMPTS:
                execution.status = Execution.Status.DEAD
            else:
                execution.available_at = now + timedelta(seconds=15 * 2 ** (execution.retries - 1))
        except Exception as error:
            execution.status, execution.error = Execution.Status.DEAD, "action_failed"
            logger.error("FlowEngine execution %s failed with %s", execution.pk, type(error).__name__)
        else:
            execution.status = Execution.Status.SUCCEEDED if changed else Execution.Status.SKIPPED
            execution.error = "" if changed else "action_not_applicable"
            if changed and node:
                execution.cursor += 1
                execution.retries = 0
                if execution.cursor < len(execution.program):
                    execution.status = Execution.Status.PENDING
    persist_attempt(execution)


def visual_enabled(agency_id):
    return "visual_automation" in available_modules(agency_id)


def persist_attempt(execution):
    execution.attempts += 1
    execution.save(update_fields=["status", "error", "retries", "attempts", "available_at", "deadline_at", "cursor"])
    Step.objects.create(
        execution=execution, attempt=execution.attempts, outcome=execution.status, code=execution.error,
    )


@transaction.atomic
def retry_dead(membership, execution_id):
    Agency.objects.select_for_update().get(pk=membership.agency_id)
    membership = Membership.objects.get(pk=membership.pk)
    require_access(membership, MANAGE, "automation")
    execution = Execution.objects.get(
        pk=execution_id, version__definition__agency_id=membership.agency_id, event__agency_id=membership.agency_id,
    )
    if execution.status != Execution.Status.DEAD:
        return False
    now = timezone.now()
    execution.status = Execution.Status.PENDING
    execution.retries = 0
    execution.error = ""
    execution.available_at = now
    execution.deadline_at = now + timedelta(hours=24)
    execution.save(update_fields=["status", "retries", "error", "available_at", "deadline_at"])
    audit(membership, "automation.retried", execution.pk)
    return True


def cancel_pending(agency_id, event_type, subject_ids, reason):
    Execution.objects.filter(
        event__agency_id=agency_id, event__type=event_type, event__subject_id__in=subject_ids,
        status__in=[Execution.Status.PENDING, Execution.Status.WAITING],
    ).update(status=Execution.Status.CANCELLED, error=reason)


def cancel_unavailable_modules(agency_id):
    modules = available_modules(agency_id)
    unavailable = [
        key for key, trigger in triggers.items()
        if "automation" not in modules or trigger.module not in modules
    ]
    if unavailable:
        Execution.objects.filter(
            version__definition__agency_id=agency_id, event__agency_id=agency_id,
            version__trigger__in=unavailable, status__in=[Execution.Status.PENDING, Execution.Status.WAITING],
        ).update(status=Execution.Status.CANCELLED, error="entitlement_revoked")

    if "visual_automation" not in modules:
        Execution.objects.filter(
            event__agency_id=agency_id, version__definition__agency_id=agency_id,
            status__in=[Execution.Status.PENDING, Execution.Status.WAITING],
        ).exclude(version__graph={}).update(status=Execution.Status.CANCELLED, error="entitlement_revoked")


@transaction.atomic
def decide_execution(member, execution_id, approved):
    Agency.objects.select_for_update().get(pk=member.agency_id)
    member = Membership.objects.get(pk=member.pk)
    require_access(member, MANAGE, "visual_automation")
    execution = Execution.objects.select_related("version__definition").get(
        pk=execution_id, event__agency_id=member.agency_id, version__definition__agency_id=member.agency_id,
    )
    definition = execution.version.definition
    if (execution.status != Execution.Status.WAITING or execution.deadline_at <= timezone.now()
            or not definition.enabled or definition.version_id != execution.version_id):
        return False
    execution.cursor += int(approved)
    execution.status = Execution.Status.PENDING if approved else Execution.Status.CANCELLED
    execution.error = "human_approved" if approved else "human_declined"
    execution.available_at = timezone.now()
    persist_attempt(execution)
    audit(member, "automation.human_decision", execution.pk)
    return True


@transaction.atomic
def set_workspace_pause(member, paused):
    Agency.objects.select_for_update().get(pk=member.agency_id)
    member = Membership.objects.get(pk=member.pk)
    require_access(member, MANAGE, "automation")
    control, _ = WorkspacePause.objects.get_or_create(agency_id=member.agency_id)
    if bool(control.paused_at) == paused:
        return control
    now = timezone.now()
    control.paused_at = now if paused else None
    if not paused:
        control.resumed_at = now
    control.save(update_fields=["paused_at", "resumed_at"])
    if paused:
        Execution.objects.filter(
            event__agency_id=member.agency_id, version__definition__agency_id=member.agency_id,
            status__in=[Execution.Status.PENDING, Execution.Status.WAITING],
        ).update(status=Execution.Status.CANCELLED, error="workspace_paused")
    audit(member, "automation.workspace_paused" if paused else "automation.workspace_resumed", member.agency_id)
    return control

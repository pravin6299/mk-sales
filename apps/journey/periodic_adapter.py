from datetime import timedelta

from django.utils.dateparse import parse_date

from apps.agencies.models import Membership
from apps.flowengine.registry import Action, Trigger, register_action, register_trigger
from apps.notifications.services import send_workflow_alert
from apps.platform_core.services import available_modules

from .flow_adapter import no_parameters, owners
from .models import Deal, Task
from .services import create_workflow_task


def owner_summary(event, parameters):
    end = parse_date(event.data.get("period_end", ""))
    if not end:
        return False
    start = end - timedelta(days=6) if event.type == "workspace.weekly" else end
    deals = Deal.objects.filter(lead__agency_id=event.agency_id, created_at__date__range=(start, end)).count()
    return owners(event, f"Business summary · {deals} deal(s) opened from {start} to {end}.")


def employee_summary(event, parameters):
    if "delivery" not in available_modules(event.agency_id):
        return False
    assigned = Task.objects.filter(project__deal__lead__agency_id=event.agency_id, completed_at__isnull=True)
    sent = False
    for person in Membership.objects.filter(
        pk__in=assigned.values("assignee_id"), agency_id=event.agency_id, active=True, user__is_active=True,
    ).exclude(role=Membership.Role.CLIENT).select_related("user"):
        count = assigned.filter(assignee=person).count()
        sent = send_workflow_alert(event, person, f"Daily work summary · {count} open assigned task(s).") or sent
    return sent


def won_task_parameters(agency_id, parameters):
    from rest_framework import serializers

    title = parameters.get("title")
    if not isinstance(title, str) or not title.strip() or len(title) > 120:
        raise serializers.ValidationError({"title": "Enter a task title up to 120 characters."})
    return {"title": title.strip()}


def won_task(event, parameters):
    return create_workflow_task(event.agency_id, event.subject_id, parameters["title"])


def register():
    register_trigger("workspace.daily", Trigger("workspace.daily", 1, "crm", {}, label="Every day after 8 a.m. workspace time"))
    register_trigger("workspace.weekly", Trigger("workspace.weekly", 1, "crm", {}, label="Mondays after 8 a.m. workspace time"))
    register_trigger("deal.won", Trigger("deal.won", 1, "delivery", {}, label="When a won deal creates a project"))
    for key, action, label, validator, handler in (
        ("workspace.daily", "workspace.daily.owner", "Send owner a daily business summary", no_parameters, owner_summary),
        ("workspace.daily", "workspace.daily.employee", "Send employees their work summary", no_parameters, employee_summary),
        ("workspace.weekly", "workspace.weekly.owner", "Send owner a weekly business summary", no_parameters, owner_summary),
        ("deal.won", "deal.won.task", "Create a task in the won project", won_task_parameters, won_task),
    ):
        register_action(action, Action(key, label, validator, handler))

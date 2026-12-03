from rest_framework import serializers

from apps.agencies.models import Membership
from apps.flowengine.registry import Action, Trigger, register_action, register_trigger

from .models import Lead
from .services import assign_unassigned_from_workflow, rotate_unassigned_from_workflow


class AssignmentParameters(serializers.Serializer):
    assignee = serializers.IntegerField(min_value=1)


def assign_parameters(agency_id, parameters):
    serializer = AssignmentParameters(data=parameters)
    serializer.is_valid(raise_exception=True)
    assignee_id = serializer.validated_data["assignee"]
    if not Membership.objects.filter(
        pk=assignee_id, agency_id=agency_id, active=True,
        role__in=[
            Membership.Role.OWNER, Membership.Role.ADMIN, Membership.Role.MANAGER, Membership.Role.SALES,
        ],
    ).exists():
        raise serializers.ValidationError({"assignee": "Choose an active sales workspace member."})
    return {"assignee": assignee_id}


def assign(event, parameters):
    return assign_unassigned_from_workflow(
        agency_id=event.agency_id, lead_id=event.subject_id, assignee_id=parameters["assignee"],
    )


def no_parameters(agency_id, parameters):
    if parameters:
        raise serializers.ValidationError({"parameters": "This template has no action parameters."})
    return {}


def rotate(event, parameters):
    return rotate_unassigned_from_workflow(agency_id=event.agency_id, lead_id=event.subject_id)


def register():
    register_trigger("lead.created", Trigger(
        "lead.created", 1, "crm", {"source": tuple(Lead.Source.values)}, label="When a lead is created",
    ))
    register_action("lead.assign", Action("lead.created", "Assign new lead", assign_parameters, assign))
    register_action("lead.rotate", Action("lead.created", "Round-robin sales assignment", no_parameters, rotate))
    register_trigger("lead.followup.scheduled", Trigger(
        "lead.followup.scheduled", 1, "crm", {"source": tuple(Lead.Source.values)},
        label="When a lead follow-up is due", schedule_field="due_on",
    ))
    register_action("lead.followup.remind", Action(
        "lead.followup.scheduled", "Remind the lead assignee", no_parameters, remind_follow_up,
    ))
    register_action("lead.followup.escalate", Action(
        "lead.followup.scheduled", "Escalate missed follow-up to the owner", no_parameters, escalate_follow_up,
    ))


def remind_follow_up(event, parameters):
    from apps.notifications.services import send_workflow_alert

    lead = Lead.objects.filter(pk=event.subject_id, agency_id=event.agency_id, archived=False).select_related(
        "assignee__user",
    ).first()
    if (
        lead is None or lead.assignee is None or lead.status == Lead.Status.CLOSED
        or lead.follow_up is None or lead.follow_up.isoformat() != event.data.get("due_on")
        or not lead.assignee.allows("crm.view_lead")
    ):
        return False
    return send_workflow_alert(event, lead.assignee, "A lead follow-up is due.")


def escalate_follow_up(event, parameters):
    from zoneinfo import ZoneInfo

    from django.utils import timezone

    from apps.journey.flow_adapter import owners

    lead = Lead.objects.filter(pk=event.subject_id, agency_id=event.agency_id, archived=False).exclude(
        status=Lead.Status.CLOSED,
    ).select_related("agency").first()
    if (lead is None or lead.follow_up is None or lead.follow_up.isoformat() != event.data.get("due_on")
            or lead.follow_up >= timezone.localdate(timezone=ZoneInfo(lead.agency.timezone))):
        return False
    return owners(event, "An open lead follow-up is overdue.")

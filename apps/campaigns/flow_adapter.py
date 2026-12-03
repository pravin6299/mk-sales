from zoneinfo import ZoneInfo

from django.utils import timezone

from apps.flowengine.registry import Action, Trigger, register_action, register_trigger
from apps.journey.flow_adapter import no_parameters
from apps.notifications.services import send_workflow_alert

from .models import Campaign, ContentItem


def remind_campaign(event, parameters):
    campaign = Campaign.objects.filter(
        pk=event.subject_id, project__deal__lead__agency_id=event.agency_id,
    ).select_related("manager__user", "project__deal__lead__agency").first()
    if campaign is None:
        return False
    date = campaign.starts_on if event.type == "campaign.starts" else campaign.ends_on
    today = timezone.localdate(timezone=ZoneInfo(campaign.project.deal.lead.agency.timezone))
    if date.isoformat() != event.data.get("due_on") or today > campaign.ends_on:
        return False
    message = "A campaign starts today." if event.type == "campaign.starts" else "A campaign is due to end."
    return send_workflow_alert(event, campaign.manager, message)


def remind_content(event, parameters):
    content = ContentItem.objects.filter(
        pk=event.subject_id, campaign__project__deal__lead__agency_id=event.agency_id,
    ).exclude(status=ContentItem.Status.PUBLISHED).select_related("assignee__user").first()
    if content is None:
        return False
    return send_workflow_alert(event, content.assignee, "A content item is due.")


def register():
    for trigger, action_label, clock, handler in (
        ("campaign.starts", "Remind the campaign manager about the start", "due_on", remind_campaign),
        ("campaign.ends", "Remind the campaign manager about the end", "due_on", remind_campaign),
        ("content.deadline", "Remind the content assignee about the deadline", "due_at", remind_content),
    ):
        register_trigger(trigger, Trigger(trigger, 1, "campaigns", {}, label=action_label, schedule_field=clock))
        register_action(f"{trigger}.notify", Action(trigger, action_label, no_parameters, handler))

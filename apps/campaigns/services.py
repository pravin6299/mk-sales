from zoneinfo import ZoneInfo

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.agencies.models import Agency, Membership
from apps.documents.models import LeadAttachment
from apps.flowengine.services import cancel_pending
from apps.journey.models import Deliverable, Project
from apps.platform_core.services import record_domain_change, require_access

from .models import AssetVersion, Campaign, ContentItem, CreativeAsset, Observation

MANAGE = "campaigns.change_campaign"


class StateConflict(Exception):
    pass


def scope(member):
    return Campaign.objects.filter(project__deal__lead__agency_id=member.agency_id)


def lock(member):
    Agency.objects.select_for_update().get(pk=member.agency_id)
    fresh = get_object_or_404(Membership, pk=member.pk, active=True, user__is_active=True)
    require_access(fresh, MANAGE, "campaigns")
    return fresh


def staff(member, pk):
    return get_object_or_404(Membership.objects.exclude(role=Membership.Role.CLIENT),
                             pk=pk, agency_id=member.agency_id, active=True, user__is_active=True)


def emit(member, event, row, version=1, **data):
    record_domain_change(
        agency_id=member.agency_id, actor_id=member.user_id, event_type=event,
        subject_id=row.pk, aggregate_version=version, data=data,
    )


@transaction.atomic
def create_campaign(member, project_id, manager_id, **values):
    member = lock(member)
    project = get_object_or_404(Project.objects.select_related("client__quotation"), pk=project_id,
                                deal__lead__agency_id=member.agency_id)
    if values["ends_on"] < values["starts_on"]:
        raise StateConflict("The campaign end date must follow its start date.")
    campaign = Campaign.objects.create(project=project, manager=staff(member, manager_id),
                                       currency=project.client.quotation.currency, **values)
    emit(member, "campaign.starts", campaign, due_on=campaign.starts_on.isoformat())
    emit(member, "campaign.ends", campaign, due_on=campaign.ends_on.isoformat())
    return campaign


@transaction.atomic
def create_content(member, campaign_id, assignee_id, **values):
    member = lock(member)
    campaign = get_object_or_404(scope(member), pk=campaign_id)
    zone = ZoneInfo(member.agency.timezone)
    deadline_day = timezone.localdate(values["deadline"], zone)
    if not campaign.starts_on <= deadline_day <= campaign.ends_on:
        raise StateConflict("The content deadline must fall within the campaign dates.")
    row = ContentItem.objects.create(campaign=campaign, assignee=staff(member, assignee_id), **values)
    emit(member, "content.deadline", row, due_at=row.deadline.isoformat())
    return row


@transaction.atomic
def create_asset(member, campaign_id, **values):
    member = lock(member)
    return CreativeAsset.objects.create(campaign=get_object_or_404(scope(member), pk=campaign_id), **values)


@transaction.atomic
def append_version(member, campaign_id, asset_id, file_id, revision_note):
    member = lock(member)
    campaign = get_object_or_404(scope(member), pk=campaign_id)
    asset = get_object_or_404(CreativeAsset, campaign=campaign, pk=asset_id)
    file = get_object_or_404(LeadAttachment, pk=file_id, lead_id=campaign.project.deal.lead_id,
                             scan_state=LeadAttachment.ScanState.CLEAN)
    latest = asset.versions.order_by("-number").first()
    if latest and latest.file_id == file_id and latest.revision_note == revision_note:
        return latest
    version = AssetVersion.objects.create(asset=asset, number=latest.number + 1 if latest else 1,
                                          file=file, revision_note=revision_note)
    emit(member, "creative.version.added", version)
    return version


@transaction.atomic
def advance_content(member, campaign_id, item_id, action, version_id=None, deliverable_id=None):
    member = lock(member)
    campaign = get_object_or_404(scope(member), pk=campaign_id)
    item = get_object_or_404(ContentItem, campaign=campaign, pk=item_id)
    options = {
        "review": ("planned", "review"), "approve": ("review", "approved"), "publish": ("approved", "published"),
    }
    before, after = options[action]
    if item.status == after:
        return item
    if item.status != before:
        raise StateConflict("This content item is at a different stage.")
    if action == "review":
        item.asset_version = get_object_or_404(AssetVersion, pk=version_id, asset__campaign=campaign,
                                               file__lead_id=campaign.project.deal.lead_id, file__scan_state="clean")
        if deliverable_id:
            item.client_deliverable = get_object_or_404(
                Deliverable, pk=deliverable_id, project=campaign.project,
                review__attachment_id=item.asset_version.file_id, review__share__project=campaign.project,
            )
    if action == "publish":
        if not AssetVersion.objects.filter(pk=item.asset_version_id, file__scan_state="clean").exists():
            raise StateConflict("The reviewed file is unavailable.")
        if item.client_deliverable_id and (
            not item.client_deliverable.accepted_at or
            Deliverable.objects.filter(project=campaign.project, version__gt=item.client_deliverable.version).exists()
        ):
            raise StateConflict("Wait for client approval of the current creative version.")
        item.published_at = timezone.now()
        cancel_pending(member.agency_id, "content.deadline", [item.pk], "content_published")
    item.status = after
    item.save(update_fields=["asset_version", "client_deliverable", "published_at", "status"])
    emit(member, f"content.{after}", item)
    return item


@transaction.atomic
def record_metric(member, campaign_id, metric, observed_on, value):
    member = lock(member)
    campaign = get_object_or_404(scope(member), pk=campaign_id)
    if not campaign.starts_on <= observed_on <= campaign.ends_on:
        raise StateConflict("Record performance inside the campaign dates.")
    row, _ = Observation.objects.update_or_create(campaign=campaign, metric=metric, observed_on=observed_on,
                                                   defaults={"value": value})
    return row

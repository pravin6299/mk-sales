from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q

from apps.agencies.models import Agency, Membership
from apps.notifications.models import LeadCreatedEvent
from apps.notifications.services import dispatch_after_commit

from apps.platform_core.services import available_modules, record_domain_change, require_access

from .models import Lead


def visible_leads(membership):
    if not membership or not membership.allows("crm.view_lead"):
        return Lead.objects.none()
    if "crm" not in available_modules(membership.agency_id):
        return Lead.objects.none()
    leads = Lead.objects.filter(agency_id=membership.agency_id, archived=False)
    if not membership.allows("crm.manage_leads"):
        leads = leads.filter(Q(assignee=membership) | Q(created_by_id=membership.user_id))
    return leads.select_related("assignee__user")


@transaction.atomic
def save_lead(membership, form):
    Agency.objects.select_for_update().get(pk=membership.agency_id)
    membership = Membership.objects.get(pk=membership.pk)
    lead = form.save(commit=False)
    creating = lead._state.adding
    permission = "crm.add_lead" if creating else "crm.change_lead"
    require_access(membership, permission, "crm")
    if creating:
        lead.agency_id = membership.agency_id
        lead.created_by_id = membership.user_id
        if not membership.allows("crm.manage_leads"):
            lead.assignee = membership
    else:
        locked = visible_leads(membership).select_related(None).select_for_update().filter(pk=lead.pk)
        if locked.first() is None:
            raise PermissionDenied
    if lead.assignee and lead.assignee.agency_id != membership.agency_id:
        raise PermissionDenied
    if creating:
        lead.save()
        record_domain_change(
            agency_id=lead.agency_id, actor_id=membership.user_id,
            event_type="lead.created", subject_id=lead.pk, aggregate_version=1, data={"source": lead.source},
        )
        event = LeadCreatedEvent.objects.create(lead=lead)
        transaction.on_commit(lambda: dispatch_after_commit(event.pk))
    else:
        fields = set(form.changed_data) | {"updated_at"}
        if "phone" in fields:
            fields.add("normalized_phone")
        lead.save(update_fields=fields)
    if (creating and lead.follow_up) or "follow_up" in form.changed_data:
        emit_follow_up(membership, lead)
    return lead


@transaction.atomic
def archive_visible_lead(membership, lead_id):
    Agency.objects.select_for_update().get(pk=membership.agency_id)
    membership = Membership.objects.get(pk=membership.pk)
    require_access(membership, "crm.manage_leads", "crm")
    lead = visible_leads(membership).select_related(None).select_for_update().filter(pk=lead_id).first()
    if lead is None:
        return False
    lead.archived = True
    lead.save(update_fields=["archived", "updated_at"])
    record_domain_change(
        agency_id=lead.agency_id, actor_id=membership.user_id,
        event_type="lead.archived", subject_id=lead.pk, aggregate_version=1,
    )
    return True


@transaction.atomic
def assign_unassigned_from_workflow(*, agency_id, lead_id, assignee_id):
    Agency.objects.select_for_update().get(pk=agency_id)
    if "crm" not in available_modules(agency_id):
        return False
    assignee = Membership.objects.filter(
        pk=assignee_id, agency_id=agency_id, active=True, user__is_active=True,
        role__in=[Membership.Role.OWNER, Membership.Role.ADMIN, Membership.Role.MANAGER, Membership.Role.SALES],
    ).first()
    lead = Lead.objects.select_for_update().filter(
        pk=lead_id, agency_id=agency_id, archived=False, assignee__isnull=True,
    ).first()
    if assignee is None or lead is None:
        return False
    lead.assignee = assignee
    lead.save(update_fields=["assignee", "updated_at"])
    record_domain_change(
        agency_id=agency_id, actor_id=None, event_type="lead.assigned",
        subject_id=lead_id, aggregate_version=1, data={"origin": "flowengine", "assignee": assignee.pk},
    )
    return True


@transaction.atomic
def rotate_unassigned_from_workflow(*, agency_id, lead_id):
    from apps.platform_core.models import OutboxEvent

    Agency.objects.select_for_update().get(pk=agency_id)
    candidates = list(Membership.objects.filter(
        agency_id=agency_id, active=True, user__is_active=True, role=Membership.Role.SALES,
    ).order_by("id").values_list("id", flat=True))
    if not candidates:
        return False
    last = OutboxEvent.objects.filter(
        agency_id=agency_id, type="lead.assigned", data__origin="flowengine",
    ).order_by("-occurred_at", "-id").values_list("data", flat=True).first()
    previous = last["assignee"] if last else 0
    assignee_id = next((candidate for candidate in candidates if candidate > previous), candidates[0])
    return assign_unassigned_from_workflow(agency_id=agency_id, lead_id=lead_id, assignee_id=assignee_id)


@transaction.atomic
def schedule_follow_up(member, lead_id, follow_up):
    Agency.objects.select_for_update().get(pk=member.agency_id)
    member = Membership.objects.get(pk=member.pk)
    require_access(member, "crm.change_lead", "crm")
    lead = visible_leads(member).filter(pk=lead_id).first()
    if lead is None:
        raise Lead.DoesNotExist
    if lead.follow_up != follow_up:
        lead.follow_up = follow_up
        lead.save(update_fields=["follow_up", "updated_at"])
        emit_follow_up(member, lead)
    return lead


def emit_follow_up(member, lead):
    from apps.flowengine.services import cancel_pending
    from apps.platform_core.models import OutboxEvent

    cancel_pending(lead.agency_id, "lead.followup.scheduled", [lead.pk], "follow_up_changed")

    previous = OutboxEvent.objects.filter(
        agency_id=lead.agency_id, subject_id=lead.pk, type="lead.followup.scheduled",
    ).order_by("-aggregate_version").first()
    record_domain_change(
        agency_id=lead.agency_id, actor_id=member.user_id, event_type="lead.followup.scheduled",
        subject_id=lead.pk, aggregate_version=previous.aggregate_version + 1 if previous else 1,
        data={"source": lead.source, "due_on": lead.follow_up.isoformat() if lead.follow_up else None},
    )

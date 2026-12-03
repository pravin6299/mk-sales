from apps.agencies.models import Membership

from apps.platform_core.services import available_modules

from .services import inbox, workflow_inbox


def navigation(request):
    membership = request.membership
    if not request.user.is_authenticated:
        return {}
    notifications = inbox(membership)
    crm_enabled = membership and "crm" in available_modules(membership.agency_id)
    return {
        "workspaces": Membership.objects.filter(
            user=request.user, active=True,
        ).select_related("agency").order_by("agency__name"),
        "can_view_leads": crm_enabled and membership.allows("crm.view_lead"),
        "can_add_lead": crm_enabled and membership.allows("crm.add_lead"),
        "unread_count": notifications.filter(read_at__isnull=True).count()
            + workflow_inbox(membership).filter(read_at__isnull=True).count(),
        "latest_notifications": notifications[:4],
    }

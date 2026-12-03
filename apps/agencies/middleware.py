from zoneinfo import ZoneInfo

from django.utils import timezone

from .models import Membership


class WorkspaceMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.membership = None
        if request.user.is_authenticated:
            memberships = Membership.objects.filter(
                user=request.user, active=True,
            ).select_related("agency").order_by("agency__name", "pk")
            current = request.session.get("agency_id")
            request.membership = memberships.filter(agency_id=current).first() if current else None
            if request.membership is None:
                request.membership = memberships.first()
            if request.membership:
                request.session["agency_id"] = str(request.membership.agency_id)
                with timezone.override(ZoneInfo(request.membership.agency.timezone)):
                    return self.get_response(request)
            request.session.pop("agency_id", None)
        return self.get_response(request)

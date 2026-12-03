from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .services import inbox, workflow_inbox


@login_required
def history(request):
    page = Paginator(inbox(request.membership), 25).get_page(request.GET.get("page"))
    return render(request, "notifications.html", {"page": page, "workflow_alerts": workflow_inbox(request.membership)[:25]})


@login_required
@require_POST
def read(request, pk):
    notifications = inbox(request.membership)
    item = get_object_or_404(notifications, pk=pk)
    notifications.filter(pk=pk, read_at__isnull=True).update(read_at=timezone.now())
    if item.event.lead.archived:
        return redirect("notifications")
    return redirect("lead_detail", pk=item.event.lead_id)


@login_required
@require_POST
def read_all(request):
    inbox(request.membership).filter(read_at__isnull=True).update(read_at=timezone.now())
    workflow_inbox(request.membership).filter(read_at__isnull=True).update(read_at=timezone.now())
    return redirect("notifications")

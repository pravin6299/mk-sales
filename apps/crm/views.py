from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.platform_core.services import require_access

from .forms import LeadForm
from .models import Lead
from .services import archive_visible_lead, save_lead, visible_leads


def require_permission(request, permission):
    require_access(request.membership, permission, "crm")


@login_required
def dashboard(request):
    if not request.membership:
        if settings.DEBUG:
            return redirect("workspace_create")
        return render(request, "no_workspace.html", status=403)
    leads = visible_leads(request.membership)
    today = timezone.localdate()
    metrics = leads.aggregate(
        total=Count("pk"),
        new=Count("pk", filter=Q(status=Lead.Status.NEW)),
        qualified=Count("pk", filter=Q(status=Lead.Status.QUALIFIED)),
        followups=Count("pk", filter=Q(follow_up__lte=today) & ~Q(status=Lead.Status.CLOSED)),
    )
    counts = {row["status"]: row["total"] for row in leads.order_by().values("status").annotate(total=Count("pk"))}
    return render(request, "dashboard.html", {
        "today": today, "metrics": metrics, "recent": leads[:5],
        "status_counts": [(label, counts.get(value, 0)) for value, label in Lead.Status.choices],
        "followups": leads.filter(follow_up__isnull=False).exclude(
            status=Lead.Status.CLOSED,
        ).order_by("follow_up")[:5],
    })


@login_required
def lead_list(request):
    require_permission(request, "crm.view_lead")
    query = request.GET.get("q", "").strip()[:120]
    status = request.GET.get("status", "")
    leads = visible_leads(request.membership)
    if query:
        leads = leads.filter(
            Q(name__icontains=query) | Q(phone__icontains=query) | Q(email__icontains=query),
        )
    if status in Lead.Status.values:
        leads = leads.filter(status=status)
    page = Paginator(leads, 20).get_page(request.GET.get("page"))
    return render(request, "leads.html", {
        "page": page, "query": query, "status": status, "statuses": Lead.Status.choices,
    })


@login_required
def lead_detail(request, pk):
    lead = get_object_or_404(visible_leads(request.membership), pk=pk)
    return render(request, "lead.html", {
        "lead": lead,
        "can_edit": request.membership.allows("crm.change_lead"),
        "can_archive": request.membership.allows("crm.manage_leads"),
    })


@login_required
def lead_form(request, pk=None):
    require_permission(request, "crm.change_lead" if pk else "crm.add_lead")
    lead = get_object_or_404(visible_leads(request.membership), pk=pk) if pk else None
    form = LeadForm(
        request.POST if request.method == "POST" else None, instance=lead,
        membership=request.membership,
    )
    if request.method == "POST" and form.is_valid():
        try:
            saved = save_lead(request.membership, form)
        except IntegrityError:
            if not Lead.objects.filter(
                agency_id=request.membership.agency_id,
                normalized_phone=form.instance.normalized_phone,
            ).exclude(pk=form.instance.pk).exists():
                raise
            form.add_error("phone", "This phone number is already in use in this workspace.")
        else:
            messages.success(request, "Lead updated." if pk else "Lead added.")
            return redirect("lead_detail", pk=saved.pk)
    return render(request, "form.html", {
        "title": "Edit lead" if pk else "Add lead",
        "submit": "Save changes" if pk else "Create lead", "form": form,
    })


@login_required
@require_POST
def archive_lead(request, pk):
    require_permission(request, "crm.manage_leads")
    if not archive_visible_lead(request.membership, pk):
        raise Http404
    messages.success(request, "Lead archived.")
    return redirect("leads")

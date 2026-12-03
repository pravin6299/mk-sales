from django.conf import settings
from django.http import Http404
from django import forms
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.platform_core.models import ModuleEntitlement

from .models import Agency, Membership


class WorkspaceForm(forms.ModelForm):
    class Meta:
        model = Agency
        fields = ("name",)
        labels = {"name": "Agency name"}


@login_required
def create_workspace(request):
    if not settings.DEBUG:
        raise Http404
    form = WorkspaceForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            agency = form.save()
            modules = ["crm", "automation", "delivery"]
            if settings.SANDBOX_LEDGER_ENABLED:
                modules.append("finance")
            for module in modules:
                ModuleEntitlement.objects.create(agency=agency, module=module, allocated=True, enabled=True)
            Membership.objects.create(agency=agency, user=request.user, role=Membership.Role.OWNER)
        request.session["agency_id"] = str(agency.pk)
        return redirect("dashboard")
    return render(request, "form.html", {
        "title": "Create workspace", "submit": "Create workspace", "form": form,
    })


@login_required
@require_POST
def switch_workspace(request, agency_id):
    membership = get_object_or_404(Membership, agency_id=agency_id, user=request.user, active=True)
    request.session["agency_id"] = str(membership.agency_id)
    return redirect("dashboard")

import os
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.agencies.models import Agency, Membership
from apps.crm.forms import LeadForm
from apps.crm.services import save_lead
from apps.platform_core.models import ModuleEntitlement


class Command(BaseCommand):
    help = "Create two fictional demo workspaces in a development environment."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Demo data requires DJANGO_DEBUG=1.")
        password = os.getenv("AGENCYFLOW_DEMO_PASSWORD")
        if not password:
            raise CommandError("Set AGENCYFLOW_DEMO_PASSWORD.")
        try:
            validate_password(password)
        except ValidationError as error:
            raise CommandError(" ".join(error.messages)) from error
        for username, agency_name, prefix in (
            ("mk-demo-owner", "MK Publicity Demo", "MK"),
            ("studio-demo-owner", "Sample Creative Studio", "Studio"),
        ):
            user, created = get_user_model().objects.get_or_create(username=username)
            if not created:
                if not user.check_password(password) or not Membership.objects.filter(
                    user=user, agency__name=agency_name, role=Membership.Role.OWNER,
                ).exists():
                    raise CommandError(f"Demo username {username} already exists.")
                continue
            user.set_password(password)
            user.save(update_fields=["password"])
            agency = Agency.objects.create(name=agency_name)
            for module in ("crm", "automation"):
                ModuleEntitlement.objects.create(agency=agency, module=module, allocated=True, enabled=True)
            membership = Membership.objects.create(user=user, agency=agency, role=Membership.Role.OWNER)
            for index, (name, source, status, due) in enumerate((
                ("Willow House Launch", "instagram", "new", 1),
                ("Harbor Studio Refresh", "website", "contacted", 3),
                ("Juniper Retail Campaign", "referral", "qualified", 5),
                ("Blue Finch Brand Strategy", "facebook", "new", 8),
                ("Cedar Lane Website", "phone", "closed", None),
            ), start=10):
                form = LeadForm({
                    "name": f"{prefix} · {name}",
                    "phone": f"202-555-01{index}",
                    "source": source,
                    "status": status,
                    "assignee": membership.pk,
                    "follow_up": timezone.localdate() + timedelta(days=due) if due is not None else "",
                }, membership=membership)
                if not form.is_valid():
                    raise CommandError(form.errors.as_text())
                save_lead(membership, form)
        self.stdout.write(self.style.SUCCESS("Demo workspaces ready."))

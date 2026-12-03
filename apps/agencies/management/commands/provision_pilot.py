import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from apps.agencies.models import Agency, Invitation, Membership
from apps.platform_core.models import AuditEntry, ModuleEntitlement


class Command(BaseCommand):
    help = "Provision a pilot workspace and print a one-time invitation path without sending email."

    def add_arguments(self, parser):
        parser.add_argument("name")
        parser.add_argument("owner_email")

    @transaction.atomic
    def handle(self, *args, **options):
        name = options["name"].strip()
        email = options["owner_email"].strip()
        try:
            validate_email(email)
        except ValidationError as error:
            raise CommandError("Provide a valid owner email.") from error
        if not 0 < len(name) <= 120:
            raise CommandError("Provide a workspace name of 1 to 120 characters.")
        agency = Agency.objects.create(name=name)
        modules = ["crm", "automation", "delivery"]
        if settings.SANDBOX_LEDGER_ENABLED:
            modules.append("finance")
        for module in modules:
            ModuleEntitlement.objects.create(agency=agency, module=module, allocated=True, enabled=True)
        token = secrets.token_urlsafe(32)
        invite = Invitation.objects.create(
            agency=agency, email=email, role=Membership.Role.OWNER,
            digest=hashlib.sha256(token.encode()).hexdigest(),
            expires_at=timezone.now() + timedelta(hours=24),
        )
        AuditEntry.objects.create(agency=agency, action="pilot.provisioned", subject_id=str(invite.pk))
        path = reverse("invitation_open", args=[token])
        transaction.on_commit(lambda: self.stdout.write(path))

import os

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.agencies.models import Membership
from apps.platform_core.models import AuditEntry

from ...connectors import CredentialUnavailable, seal
from ...models import Connection


class Command(BaseCommand):
    help = "Set up a signed website inquiry connection without printing its secret."

    def add_arguments(self, parser):
        parser.add_argument("membership_id", type=int)

    @transaction.atomic
    def handle(self, *args, **options):
        secret = os.getenv("WEBSITE_WEBHOOK_SECRET", "")
        if len(secret) < 32:
            raise CommandError("Set WEBSITE_WEBHOOK_SECRET to a strong random secret of at least 32 characters.")
        member = Membership.objects.filter(
            pk=options["membership_id"], active=True, user__is_active=True,
            role__in=[Membership.Role.OWNER, Membership.Role.ADMIN],
        ).first()
        if member is None:
            raise CommandError("Choose an active workspace owner or admin membership.")
        row = Connection(agency=member.agency, service_member=member, provider=Connection.Provider.WEBSITE)
        try:
            row.sealed_credentials = seal(row, {"webhook_secret": secret})
        except CredentialUnavailable as error:
            raise CommandError(str(error)) from error
        row.save()
        AuditEntry.objects.create(
            agency=member.agency, action="connector.created", subject_id=str(row.pk),
            details={"provider": row.provider},
        )
        self.stdout.write(str(row.pk))

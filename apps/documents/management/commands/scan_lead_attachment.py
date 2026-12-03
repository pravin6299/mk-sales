from django.core.management.base import BaseCommand

from apps.documents.services import scan_attachment


class Command(BaseCommand):
    help = "Run the configured ClamAV scanner on one quarantined lead attachment."

    def add_arguments(self, parser):
        parser.add_argument("attachment_id")

    def handle(self, *args, **options):
        state = scan_attachment(options["attachment_id"])
        self.stdout.write(str(state))

from cryptography.exceptions import InvalidTag
from django.core.management.base import BaseCommand, CommandError

from wallet.fields import cipher
from wallet.models import School


class Command(BaseCommand):
    help = "Verify the configured key before starting the web workers."

    def handle(self, **options):
        cipher()
        try:
            School.objects.values_list("upi", flat=True).first()
        except InvalidTag as exc:
            raise CommandError(
                "Cannot decrypt school data. Restore the matching FIELD_KEY."
            ) from exc

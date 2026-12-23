from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from wallet.models import Deposit, Entry, School, Student, User


class Command(BaseCommand):
    help = "Create local fictional demo accounts once."

    @transaction.atomic
    def handle(self, **options):
        if settings.PRODUCTION:
            raise CommandError("Disabled in production.")
        if User.objects.filter(username__endswith="@demo.invalid").exists():
            self.stdout.write("Demo accounts already present. Existing data unchanged.")
            return
        school = School.objects.create(name="Maple Grove School", upi="sample@invalid")

        def account(role, name):
            email = role + "@demo.invalid"
            return User.objects.create_user(
                email,
                email,
                "Maple-Pilot-42",
                school=school,
                role=role,
                first_name=name,
            )

        admin = account("manager", "School office")
        parent = account("parent", "Parent")
        shop = account("shop", "Canteen")
        child = Student.objects.create(
            parent=parent,
            name="Aarav Mehta",
            grade="7B",
            pin=make_password("654321"),
            frozen=False,
        )
        deposit = Deposit.objects.create(
            student=child,
            amount=50000,
            reference="000000000001",
            reviewed_by=admin,
            reviewed_at=timezone.now(),
            status="approved",
        )
        Entry.objects.create(
            student=child,
            amount=deposit.amount,
            actor=admin,
            kind="credit",
            note=deposit.reference,
            deposit=deposit,
        )
        Entry.objects.create(
            student=child, amount=6500, shop=shop, actor=shop, kind="sale", note="Lunch"
        )
        Deposit.objects.create(student=child, amount=10000, reference="000000000002")
        self.stdout.write("Demo ready. See README for logins.")

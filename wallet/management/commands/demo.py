import uuid
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from wallet.models import Deposit, Entry, School, Student, User


class Command(BaseCommand):
    help = "Create fictional accounts locally or in an explicitly temporary preview."

    def add_arguments(self, parser):
        parser.add_argument("--preview", action="store_true")

    @transaction.atomic
    def handle(self, **options):
        if options["preview"] and not settings.TEMPORARY_PREVIEW:
            return
        if settings.PRODUCTION and not settings.TEMPORARY_PREVIEW:
            raise CommandError("Disabled in production.")
        if User.objects.filter(username__endswith="@demo.invalid").exists():
            self.stdout.write("Demo accounts already present. Existing data unchanged.")
            return
        self.seed()
        self.stdout.write("Demo ready. See README for logins.")

    @staticmethod
    def seed(workspace=None, pin_hash=None):
        interactive = workspace is not None
        school = School.objects.create(
            name="Maple Grove School",
            upi="sample@invalid",
            is_demo=interactive or settings.TEMPORARY_PREVIEW,
            workspace=workspace,
            paid=True,
            through=timezone.localdate() + timedelta(days=365),
        )

        def account(role, name):
            email = ("superadmin" if role == "operator" else role) + "@demo.invalid"
            return User.objects.create_user(
                uuid.uuid4().hex if interactive else email,
                email,
                None if interactive else "Maple-Pilot-42",
                school=school,
                role=role,
                first_name=name,
            )

        admin = account("manager", "School office")
        parent = account("parent", "Parent")
        shop = account("shop", "Canteen")
        if interactive or settings.TEMPORARY_PREVIEW:
            account("operator", "Superadmin")
        child = Student.objects.create(
            parent=parent,
            name="Aarav Mehta",
            grade="7B",
            pin=pin_hash or make_password("654321"),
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
        if interactive or settings.TEMPORARY_PREVIEW:
            store = User.objects.create_user(
                uuid.uuid4().hex,
                "books@demo.invalid",
                school=school,
                first_name="Bookshop",
                role="shop",
            )
            for index, (name, grade, credit, sale, outlet, note) in enumerate(
                [
                    ("Nisha Kapoor", "6A", 30000, 4500, store, "Math notebook"),
                    ("Kabir Rao", "8C", 15000, 7500, shop, "Lunch and fruit"),
                    ("Anaya Shah", "5B", 40000, 8000, store, "Art supplies"),
                ],
                start=3,
            ):
                family = User.objects.create_user(
                    uuid.uuid4().hex,
                    f"family{index}@demo.invalid",
                    school=school,
                    role="parent",
                    first_name=name,
                )
                student = Student.objects.create(
                    parent=family, name=name, grade=grade, frozen=False, pin=child.pin
                )
                funding = Deposit.objects.create(
                    student=student,
                    amount=credit,
                    reference=f"{index:012d}",
                    status="approved",
                    reviewed_by=admin,
                    reviewed_at=timezone.now(),
                )
                Entry.objects.create(
                    student=student,
                    amount=credit,
                    actor=admin,
                    deposit=funding,
                    kind="credit",
                    note=funding.reference,
                )
                Entry.objects.create(
                    student=student,
                    amount=sale,
                    actor=outlet,
                    shop=outlet,
                    kind="sale",
                    note=note,
                )
            Entry.objects.create(
                actor=admin, shop=store, amount=5000, kind="payout", note="000000000006"
            )
        return school

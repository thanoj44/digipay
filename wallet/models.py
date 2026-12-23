import uuid
from datetime import timedelta

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone

from .fields import ProtectedText


def trial_end():
    return timezone.localdate() + timedelta(days=13)


class School(models.Model):
    is_demo = models.BooleanField(default=False, editable=False)
    workspace = models.UUIDField(null=True, db_index=True, editable=False)
    suspended = models.BooleanField(default=False)
    name = models.CharField(max_length=120)
    upi = ProtectedText(max_length=100, blank=True)
    paid = models.BooleanField(default=False)
    invoice_requested = models.BooleanField(default=False)
    through = models.DateField(default=trial_end)
    created = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class User(AbstractUser):
    school = models.ForeignKey(School, on_delete=models.PROTECT, null=True)
    role = models.CharField(
        max_length=12,
        choices=[
            ("manager", "School admin"),
            ("parent", "Parent"),
            ("shop", "Shop"),
            ("operator", "Superadmin"),
        ],
        blank=True,
    )

    def balance(self):
        return (
            self.sales.total("sale")
            - self.sales.total("payout")
            - self.sales.total("refund")
        )


class Student(models.Model):
    parent = models.ForeignKey(User, related_name="children", on_delete=models.PROTECT)
    name = models.CharField(max_length=100)
    grade = models.CharField(max_length=30)
    card = models.UUIDField(default=uuid.uuid4, unique=True)
    pin = models.CharField(max_length=128, blank=True)
    failures = models.PositiveSmallIntegerField(default=0)
    frozen = models.BooleanField(default=True)
    limit = models.PositiveIntegerField(default=20000)

    def balance(self):
        return (
            self.entries.total("credit")
            + self.entries.total("refund")
            - self.entries.total("sale")
        )


class Deposit(models.Model):
    student = models.ForeignKey(Student, on_delete=models.PROTECT)
    reference = ProtectedText(max_length=12)
    scope = models.PositiveBigIntegerField(default=0, editable=False)
    amount = models.PositiveIntegerField()
    status = models.CharField(max_length=10, default="pending")
    created = models.DateTimeField(auto_now_add=True)
    reviewed_by = models.ForeignKey(User, null=True, on_delete=models.PROTECT)
    reviewed_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["scope", "reference"], name="unique_deposit_reference"
            )
        ]

    def save(self, *args, **kwargs):
        if self._state.adding:
            school = self.student.parent.school
            self.scope = school.pk if school.is_demo else 0
        super().save(*args, **kwargs)


class Ledger(models.QuerySet):
    def total(self, kind):
        return self.filter(kind=kind).aggregate(value=models.Sum("amount", default=0))[
            "value"
        ]


class Entry(models.Model):
    objects = Ledger.as_manager()
    key = models.UUIDField(unique=True, default=uuid.uuid4)
    scope = models.PositiveBigIntegerField(default=0, editable=False)
    actor = models.ForeignKey(User, on_delete=models.PROTECT)
    student = models.ForeignKey(
        Student, related_name="entries", on_delete=models.PROTECT, null=True
    )
    shop = models.ForeignKey(
        User, related_name="sales", on_delete=models.PROTECT, null=True
    )
    deposit = models.OneToOneField(Deposit, null=True, on_delete=models.PROTECT)
    original = models.OneToOneField(
        "self", related_name="reversal", null=True, on_delete=models.PROTECT
    )
    kind = models.CharField(
        max_length=10,
        choices=[
            ("sale", "Purchase"),
            ("credit", "Top-up"),
            ("payout", "Settlement"),
            ("refund", "Refund"),
        ],
    )
    amount = models.PositiveIntegerField()
    note = ProtectedText(max_length=100)
    created = models.DateTimeField(auto_now_add=True, db_index=True)

    def save(self, *args, **kwargs):
        if self._state.adding and self.kind == "payout":
            school = self.actor.school
            self.scope = school.pk if school.is_demo else 0
        super().save(*args, **kwargs)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="positive_amount"
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        kind__in=["sale", "refund"],
                        student__isnull=False,
                        shop__isnull=False,
                        deposit__isnull=True,
                    )
                    | models.Q(
                        kind="payout",
                        student__isnull=True,
                        shop__isnull=False,
                        deposit__isnull=True,
                    )
                    | models.Q(
                        kind="credit",
                        student__isnull=False,
                        shop__isnull=True,
                        deposit__isnull=False,
                    )
                ),
                name="valid_parties",
            ),
            models.CheckConstraint(
                condition=models.Q(kind="refund", original__isnull=False)
                | (~models.Q(kind="refund") & models.Q(original__isnull=True)),
                name="refund_links_purchase",
            ),
            models.UniqueConstraint(
                fields=["scope", "note"],
                condition=models.Q(kind="payout"),
                name="unique_payout_reference",
            ),
        ]


class SchoolEvent(models.Model):
    school = models.ForeignKey(School, on_delete=models.PROTECT)
    actor = models.ForeignKey(User, on_delete=models.PROTECT)
    action = models.CharField(max_length=120)
    created = models.DateTimeField(auto_now_add=True)

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connections
from django.test import (
    TestCase,
    TransactionTestCase,
    override_settings,
    skipUnlessDBFeature,
)
from django.utils import timezone

from .models import Deposit, Entry, School, Student, User
from .views import Purchase, apply

FAST = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@override_settings(PASSWORD_HASHERS=FAST)
class DemoTests(TestCase):
    @override_settings(TEMPORARY_PREVIEW=True, PRODUCTION=True)
    def test_read_only_preview(self):
        call_command("demo", preview=True)
        call_command("demo", preview=True)
        self.assertEqual(Student.objects.count(), 4)
        self.assertEqual(Entry.objects.count(), 9)
        self.assertContains(self.client.get("/login/"), "Explore a sample school")
        for role in ("shop", "parent", "manager"):
            self.assertRedirects(self.client.post("/demo/", {"role": role}), "/app/")
            self.assertContains(self.client.get("/app/"), "Read-only demo")
            self.assertEqual(self.client.post("/password/", {}).status_code, 403)
        self.client.post("/app/invoice/")
        self.assertFalse(School.objects.get().invoice_requested)
        self.client.post("/logout/")
        response = self.client.post("/login/", {"username": "parent@demo.invalid", "password": "Maple-Pilot-42"})
        self.assertRedirects(response, "/app/")
        self.assertContains(self.client.get("/app/"), "₹435.00")

    @override_settings(TEMPORARY_PREVIEW=False)
    def test_no_public_login_outside_preview(self):
        call_command("demo", preview=True)
        self.assertFalse(User.objects.exists())
        self.assertEqual(self.client.post("/demo/", {"role": "manager"}).status_code, 404)


class Fixture:
    def setUp(self):
        self.school = School.objects.create(name="Maple", upi="example@invalid")
        self.manager, self.parent, self.shop = [
            User.objects.create_user(role, school=self.school, role=role)
            for role in ("manager", "parent", "shop")
        ]
        self.child = Student.objects.create(parent=self.parent, name="Sam", grade="8")
        self.post(
            self.parent, "controls", target=self.child.pk, pin="123456", limit="90"
        )
        self.post(
            self.parent,
            "deposit",
            target=self.child.pk,
            amount="100.51",
            reference="123456789012",
        )
        self.deposit = Deposit.objects.get()
        self.review = dict(target=self.deposit.pk, decision="approved")
        self.sale = dict(
            card=str(self.child.card),
            amount="60.50",
            pin="123456",
            key=uuid4(),
            note="Lunch",
        )

    def post(self, user, action, **data):
        self.client.force_login(user)
        return self.client.post("/app/" + action + "/", data)


@override_settings(PASSWORD_HASHERS=FAST)
class WalletTests(Fixture, TestCase):
    def test_encryption_and_duplicates(self):
        self.post(self.manager, "review", **self.review)
        self.post(
            self.parent,
            "deposit",
            target=self.child.pk,
            reference="123456789012",
            amount=100,
        )
        self.assertEqual(Deposit.objects.count(), 1)
        self.assertEqual(
            Deposit.objects.get(reference="123456789012").pk, self.deposit.pk
        )
        with connections["default"].cursor() as cursor:
            for table, field, expected in [
                ("wallet_school", "upi", "example@invalid"),
                ("wallet_deposit", "reference", "123456789012"),
                ("wallet_entry", "note", "123456789012"),
            ]:
                cursor.execute(f"SELECT {field} FROM {table}")
                self.assertNotIn(expected, cursor.fetchone()[0])
        call_command("checkkey")
        with override_settings(FIELD_KEY="00" * 64), self.assertRaises(CommandError):
            call_command("checkkey")

    def test_refund_permissions_and_replay(self):
        self.post(self.manager, "review", **self.review)
        self.post(self.shop, "charge", **self.sale)
        sale = Entry.objects.get(kind="sale")
        data = dict(target=sale.pk, reason="Double scan", confirm="on")
        other = User.objects.create_user(
            "other-school", school=School.objects.create(name="West"), role="manager"
        )
        self.assertEqual(self.post(other, "refund", **data).status_code, 404)
        self.assertEqual(self.post(self.shop, "refund", **data).status_code, 403)
        self.post(self.manager, "refund", **dict(data, confirm=""))
        self.assertEqual(self.child.balance(), 4001)
        for _ in range(2):
            self.post(self.manager, "refund", **data)
        self.assertEqual(Entry.objects.filter(kind="refund").count(), 1)
        self.assertEqual(self.child.balance(), 10051)
        self.assertEqual(self.shop.balance(), 0)
        page = self.client.get("/app/?kind=refund")
        self.assertEqual(page.context["balance"], 10051)
        self.assertEqual(page.context["shops"][0].available, 0)
        self.assertEqual(page.context["students"][0].available, 10051)
        self.assertContains(page, "Double scan")

    def test_no_refund_over_unsettled_balance(self):
        self.post(self.manager, "review", **self.review)
        self.post(self.shop, "charge", **self.sale)
        self.post(
            self.manager,
            "settle",
            target=self.shop.pk,
            amount="60.50",
            reference="987654321012",
        )
        self.post(
            self.manager,
            "refund",
            target=Entry.objects.get(kind="sale").pk,
            reason="Wrong item",
            confirm="on",
        )
        self.assertEqual(self.shop.balance(), 0)
        self.assertEqual(self.child.balance(), 4001)

    def test_family_tools_and_export(self):
        self.post(self.manager, "review", **self.review)
        self.post(self.shop, "charge", **self.sale)
        self.client.force_login(self.parent)
        page = self.client.get("/app/?today=1")
        self.assertContains(page, "₹29.50 available to spend today")
        self.assertContains(page, "Balance below")
        self.assertNotContains(page, "123456789012")
        self.assertNotContains(self.client.get("/app/export/"), "123456789012")
        csv = self.client.get("/app/export/?kind=sale")
        self.assertContains(csv, "Lunch")
        self.assertNotContains(csv, "credit")
        sale = Entry.objects.get(kind="sale")
        self.assertEqual(
            self.client.get(f"/app/?receipt={sale.pk}").context["entries"][0], sale
        )

    def test_invoice_never_activates_subscription(self):
        self.assertEqual(self.post(self.shop, "invoice").status_code, 403)
        self.post(self.manager, "invoice")
        self.school.refresh_from_db()
        self.assertTrue(self.school.invoice_requested)
        self.assertFalse(self.school.paid)

    def test_directory_totals(self):
        self.post(self.manager, "review", **self.review)
        self.post(self.shop, "charge", **self.sale)
        self.client.force_login(self.manager)
        page = self.client.get("/app/?q=sam")
        self.assertEqual(page.context["students"][0].available, 4001)
        self.assertEqual(page.context["shops"][0].available, 6050)
        self.assertEqual(page.context["balance"], 4001)

    def test_account_setup(self):
        self.post(
            self.manager,
            "enroll",
            name="Alex",
            grade="5",
            email="alex@example.org",
            password="Family-start-42",
        )
        self.post(
            self.manager,
            "outlet",
            name="Store",
            email="store@example.org",
            password="Shop-start-42",
        )
        self.assertTrue(Student.objects.get(name="Alex").frozen)
        self.assertEqual(
            User.objects.filter(school=self.school, role="shop").count(), 2
        )

    def test_signup_and_signin(self):
        data = dict(
            school="Trial", email="trial@example.org", password="Start-my-pilot-42"
        )
        self.assertRedirects(self.client.post("/signup/", data), "/app/")
        self.client.post("/logout/")
        response = self.client.post(
            "/login/", {"username": data["email"], "password": data["password"]}
        )
        self.assertRedirects(response, "/app/")
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_dashboards(self):
        for user, text in [
            (self.manager, "Verify top-ups"),
            (self.shop, 'name="key"'),
            (self.parent, "data:image/svg+xml;base64"),
        ]:
            self.client.force_login(user)
            self.assertContains(self.client.get("/app/"), text)

    def test_flow_and_replays(self):
        self.assertEqual(self.child.balance(), 0)
        for _ in range(2):
            self.post(self.manager, "review", **self.review)
            self.post(self.shop, "charge", **self.sale)
        self.assertEqual(self.child.balance(), 4001)
        self.assertEqual(self.shop.balance(), 6050)
        self.post(self.shop, "charge", **dict(self.sale, key=uuid4(), amount="30"))
        self.assertEqual(self.shop.balance(), 6050)
        for amount in ["70", "30", "30"]:
            self.post(
                self.manager,
                "settle",
                target=self.shop.pk,
                amount=amount,
                reference="123456789013",
            )
        self.assertEqual(self.shop.balance(), 3050)
        self.assertEqual(Entry.objects.count(), 3)

    def test_wrong_school_and_role(self):
        other = School.objects.create(name="Other")
        admin = User.objects.create_user("other", school=other, role="manager")
        self.assertEqual(
            self.post(self.parent, "review", **self.review).status_code, 403
        )
        self.assertEqual(self.post(admin, "review", **self.review).status_code, 404)
        self.post(self.manager, "review", **self.review)
        self.client.force_login(admin)
        self.assertNotContains(self.client.get("/app/export/"), self.deposit.reference)

    def test_insufficient_balance_and_pin_lock(self):
        self.post(self.shop, "charge", **self.sale)
        self.assertFalse(Entry.objects.exists())
        for _ in range(5):
            self.post(self.shop, "charge", **dict(self.sale, pin="111111"))
        self.child.refresh_from_db()
        self.assertTrue(self.child.frozen)
        self.post(self.parent, "freeze", target=self.child.pk)
        self.assertEqual(self.post(self.shop, "charge", **self.sale).status_code, 404)

    def test_expiry_and_invalid_values(self):
        self.post(self.manager, "review", **self.review)
        for value in ["-1", "0", "1.001", "NaN"]:
            self.post(self.shop, "charge", **dict(self.sale, amount=value))
        self.school.through = timezone.localdate() - timedelta(days=1)
        self.school.save()
        self.post(self.shop, "charge", **self.sale)
        self.assertEqual(self.child.balance(), 10051)


@override_settings(PASSWORD_HASHERS=FAST)
class ConcurrentTests(Fixture, TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update")
    def test_simultaneous_shops(self):
        self.post(self.manager, "review", **self.review)
        Student.objects.update(limit=20000)
        second = User.objects.create_user("second", school=self.school, role="shop")

        def charge(shop):
            try:
                form = Purchase(dict(self.sale, key=uuid4()))
                self.assertTrue(form.is_valid())
                apply(shop, "charge", form)
                return True
            except ValidationError:
                return False
            finally:
                connections.close_all()

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(charge, [self.shop, second])), 1)
        self.assertEqual(self.child.balance(), 4001)

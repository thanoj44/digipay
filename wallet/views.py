import csv
import uuid
from decimal import Decimal

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.views import PasswordChangeView
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, connection, transaction
from django.db.models import Q, Sum
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from .models import Deposit, Entry, School, Student, User


def health(request):
    with connection.cursor() as db:
        db.execute("SELECT 1")
    return HttpResponse("ok")


class Login(AuthenticationForm):
    username = forms.EmailField(label="Email address")

    def clean_username(self):
        return self.cleaned_data["username"].lower()


@require_POST
def demo_login(request):
    role = request.POST.get("role")
    if not settings.TEMPORARY_PREVIEW or role not in ("manager", "parent", "shop"):
        raise Http404
    if request.user.is_authenticated and not getattr(
        request.user.school, "is_demo", False
    ):
        raise PermissionDenied
    account = get_object_or_404(
        User,
        school__is_demo=True,
        username=f"{role}@demo.invalid",
        role=role,
        is_active=True,
        is_staff=False,
        is_superuser=False,
    )
    login(request, account, backend="django.contrib.auth.backends.ModelBackend")
    return redirect("/app/")


class ChangePassword(PasswordChangeView):
    template_name = "form.html"
    success_url = "/app/"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and getattr(
            request.user.school, "is_demo", False
        ):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)


class Account(forms.Form):
    email = forms.EmailField(max_length=150)
    password = forms.CharField(
        widget=forms.PasswordInput,
        min_length=10,
        max_length=128,
        strip=False,
        validators=[validate_password],
    )

    def create(self, school, role, name):
        email = self.cleaned_data["email"].lower()
        return User.objects.create_user(
            email,
            email,
            self.cleaned_data["password"],
            first_name=name,
            role=role,
            school=school,
        )


class Signup(Account):
    school = forms.CharField(label="School name", max_length=120)
    field_order = ["school", "email", "password"]


@sensitive_post_parameters()
def signup(request):
    form = Signup(request.POST if request.method == "POST" else None)
    if form.is_valid():
        try:
            with transaction.atomic():
                school = School.objects.create(name=form.cleaned_data["school"])
                user = form.create(school, "manager", school.name)
        except IntegrityError:
            form.add_error("email", "Unable to register this address. Try signing in.")
        else:
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            return redirect("/app/")
    return render(request, "form.html", {"form": form})


class Enroll(Account):
    name = forms.CharField(label="Student name", max_length=100)
    grade = forms.CharField(label="Class", max_length=30)
    field_order = ["name", "grade", "email", "password"]


class Outlet(Account):
    name = forms.CharField(label="Shop name", max_length=100)
    field_order = ["name", "email", "password"]


class Bank(forms.Form):
    upi = forms.RegexField(
        r"\A[\w.-]+@[a-zA-Z0-9]+\Z", max_length=100, label="School UPI ID"
    )


def money(label="Amount (₹)"):
    return forms.DecimalField(
        min_value=Decimal(".01"),
        max_value=Decimal("50000"),
        decimal_places=2,
        label=label,
    )


def pin():
    return forms.RegexField(
        r"\A[0-9]{6}\Z",
        label="6-digit school PIN",
        widget=forms.PasswordInput(
            attrs={"inputmode": "numeric", "autocomplete": "off"}
        ),
    )


class Target(forms.Form):
    target = forms.IntegerField(
        min_value=1, max_value=2**63 - 1, widget=forms.HiddenInput
    )


class Controls(Target):
    limit = money("Daily spending limit (₹)")
    pin = pin()


class Transfer(Target):
    amount = money()
    reference = forms.RegexField(r"\A[0-9]{12}\Z", label="12-digit UPI reference")


class Review(Target):
    decision = forms.ChoiceField(
        choices=[("approved", "Approve"), ("declined", "Decline")]
    )


class Refund(Target):
    reason = forms.CharField(
        label="Reason for full refund", min_length=4, max_length=100
    )
    confirm = forms.BooleanField(label="Return this amount to the student wallet")


class Purchase(forms.Form):
    card = forms.UUIDField(label="Scan QR or enter card code")
    note = forms.CharField(label="Items", max_length=100)
    amount = money()
    pin = pin()
    key = forms.UUIDField(initial=uuid.uuid4, widget=forms.HiddenInput)


ACTIONS = {
    "manager": {
        "enroll": Enroll,
        "outlet": Outlet,
        "bank": Bank,
        "review": Review,
        "settle": Transfer,
        "invoice": forms.Form,
        "refund": Refund,
    },
    "parent": {"controls": Controls, "freeze": Target, "deposit": Transfer},
    "shop": {"charge": Purchase},
}


def history(user):
    entries = Entry.objects.select_related(
        "student", "shop", "actor", "reversal"
    ).order_by("-id")
    if user.role == "manager":
        return entries.filter(actor__school=user.school)
    if user.role == "parent":
        return entries.filter(student__parent=user)
    if user.role == "shop":
        return entries.filter(shop=user)
    raise PermissionDenied


def net(relation, incoming, outgoing):
    def total(kind):
        return Sum(
            f"{relation}__amount", filter=Q(**{f"{relation}__kind": kind}), default=0
        )

    base = total(incoming) - total(outgoing)
    return base + total("refund") if relation == "entries" else base - total("refund")


def filtered(entries, params):
    kind = params.get("kind", "")
    if kind in {"sale", "credit", "refund", "payout"}:
        entries = entries.filter(kind=kind)
    receipt = params.get("receipt", "").strip()
    if receipt:
        if not receipt.isascii() or not receipt.isdecimal() or len(receipt) > 18:
            return entries.none()
        entries = entries.filter(pk=int(receipt))
    if params.get("today") == "1":
        entries = entries.filter(created__date=timezone.localdate())
    return entries


@never_cache
@login_required
def dashboard(request):
    user = request.user
    if not user.school_id or user.role not in ACTIONS:
        return redirect("/admin/")
    school = user.school
    context = {name: form(auto_id=False) for name, form in ACTIONS[user.role].items()}
    entries = history(user)
    context.update(
        school=school,
        entries=Paginator(filtered(entries, request.GET), 15).get_page(
            request.GET.get("activity")
        ),
        expired=school.through < timezone.localdate(),
    )
    if user.role == "manager":
        students = Student.objects.filter(parent__school=school).select_related(
            "parent"
        )
        count = students.count()
        term = request.GET.get("q", "").strip()[:100]
        if term:
            students = students.filter(
                Q(name__icontains=term) | Q(parent__username__icontains=term)
            )
        students = students.annotate(
            available=net("entries", "credit", "sale")
        ).order_by("-id")
        totals = entries.aggregate(
            credits=Sum("amount", filter=Q(kind="credit"), default=0),
            purchases=Sum("amount", filter=Q(kind="sale"), default=0),
            refunds=Sum("amount", filter=Q(kind="refund"), default=0),
        )
        context.update(
            students=Paginator(students, 25).get_page(request.GET.get("page")),
            term=term,
            count=count,
            shops=User.objects.filter(school=school, role="shop").annotate(
                available=net("sales", "sale", "payout")
            ),
            volume=totals["purchases"] - totals["refunds"],
            balance=totals["credits"] - totals["purchases"] + totals["refunds"],
            deposits=Deposit.objects.filter(
                student__parent__school=school, status="pending"
            )
            .select_related("student")
            .order_by("id"),
        )
    elif user.role == "parent":
        children = list(
            user.children.annotate(
                available=net("entries", "credit", "sale"),
                spent=Sum(
                    "entries__amount",
                    filter=Q(
                        entries__kind="sale",
                        entries__created__date=timezone.localdate(),
                    ),
                    default=0,
                ),
            )
        )
        for child in children:
            child.remaining = max(0, min(child.limit - child.spent, child.available))
        context.update(
            students=children,
            deposits=Deposit.objects.filter(student__parent=user).order_by("-id")[:20],
        )
    else:
        context.update(
            volume=entries.filter(created__date=timezone.localdate()).total("sale")
        )
    return render(request, "dashboard.html", context)


def purchase(user, data):
    shop = User.objects.select_for_update().get(pk=user.pk)
    if shop.sales.filter(key=data["key"]).exists():
        return "This checkout was already recorded."
    student = get_object_or_404(
        Student.objects.select_for_update(of=("self",)),
        parent__school=user.school,
        card=data["card"],
    )
    if student.frozen:
        raise ValidationError("Card frozen. Ask the parent to activate it.")
    if not check_password(data["pin"], student.pin):
        student.failures += 1
        student.frozen = student.failures >= 5
        student.save()
        return None
    amount = int(data["amount"] * 100)
    spent = student.entries.filter(created__date=timezone.localdate()).total("sale")
    if spent + amount > student.limit:
        raise ValidationError("Daily limit exceeded.")
    if amount > student.balance():
        raise ValidationError("Insufficient funds.")
    student.failures = 0
    student.save(update_fields=["failures"])
    Entry.objects.create(
        actor=user,
        shop=shop,
        student=student,
        amount=amount,
        note=data["note"],
        kind="sale",
        key=data["key"],
    )
    return f"₹{data['amount']:.2f} charged to {student.name}."


@transaction.atomic
def apply(user, action, form):
    data = form.cleaned_data
    school = user.school
    if action == "invoice":
        school.invoice_requested = True
        school.save(update_fields=["invoice_requested"])
        return "Invoice requested. No payment was taken."
    if school.through < timezone.localdate() and action not in (
        "freeze",
        "review",
        "settle",
        "refund",
    ):
        raise ValidationError(
            "Subscription expired. Contact your school administrator."
        )
    if action in ("enroll", "outlet"):
        if action == "outlet":
            form.create(school, "shop", data["name"])
        else:
            parent = form.create(school, "parent", "Parent")
            Student.objects.create(
                parent=parent, name=data["name"], grade=data["grade"]
            )
        return "Account created. Share credentials privately and ask the user to change their password."
    if action == "bank":
        school.upi = data["upi"]
        school.save(update_fields=["upi"])
        return "UPI details updated."
    if action == "charge":
        return purchase(user, data)
    target = data["target"]
    if action == "refund":
        sale = get_object_or_404(Entry, kind="sale", pk=target, shop__school=school)
        # Match the purchase lock order. Recheck after acquiring the shop lock.
        shop = User.objects.select_for_update().get(pk=sale.shop_id)
        student = Student.objects.select_for_update().get(pk=sale.student_id)
        if Entry.objects.filter(original=sale).exists():
            raise ValidationError("This purchase has already been refunded.")
        if shop.balance() < sale.amount:
            raise ValidationError(
                "Insufficient unsettled shop funds. Reconcile with the shop first."
            )
        Entry.objects.create(
            actor=user,
            shop=shop,
            student=student,
            original=sale,
            kind="refund",
            amount=sale.amount,
            note=data["reason"],
        )
        return f"Purchase #{sale.pk} refunded to {student.name}."
    if action == "settle":
        shop = get_object_or_404(
            User.objects.select_for_update(), school=school, role="shop", pk=target
        )
        amount = int(data["amount"] * 100)
        if amount > shop.balance():
            raise ValidationError("Settlement exceeds the shop balance.")
        Entry.objects.create(
            actor=user, shop=shop, amount=amount, kind="payout", note=data["reference"]
        )
        return "External settlement recorded."
    if action == "review":
        deposit = get_object_or_404(
            Deposit.objects.select_for_update(of=("self",)),
            pk=target,
            student__parent__school=school,
        )
        if deposit.status != "pending":
            raise ValidationError("Already reviewed.")
        deposit.status = data["decision"]
        deposit.reviewed_by = user
        deposit.reviewed_at = timezone.now()
        deposit.save()
        if deposit.status == "approved":
            student = Student.objects.select_for_update().get(pk=deposit.student_id)
            Entry.objects.create(
                actor=user,
                student=student,
                deposit=deposit,
                amount=deposit.amount,
                note=deposit.reference,
                kind="credit",
            )
        return f"Top-up {deposit.status}."
    student = get_object_or_404(user.children.select_for_update(), pk=target)
    if action == "deposit":
        if not school.upi:
            raise ValidationError("School UPI ID unavailable.")
        Deposit.objects.create(
            student=student,
            reference=data["reference"],
            amount=int(data["amount"] * 100),
        )
        return "Reference submitted for school verification."
    if action == "freeze":
        student.frozen = True
        student.card = uuid.uuid4()
        student.save()
        return "Card blocked. Previous QR code invalidated."
    if action == "controls":
        student.limit = int(data["limit"] * 100)
        student.pin = make_password(data["pin"])
        student.failures = 0
        student.frozen = False
        student.save()
        return "Card active. PIN and daily limit updated."
    raise PermissionDenied


@login_required
@require_POST
@sensitive_post_parameters()
def submit(request, action):
    user = request.user
    if getattr(user.school, "is_demo", False):
        messages.info(
            request, "Shared demo data is read-only. Create a trial to make changes."
        )
        return redirect("/app/")
    if not user.school_id or action not in ACTIONS.get(user.role, {}):
        raise PermissionDenied
    form = ACTIONS[user.role][action](request.POST)
    if not form.is_valid():
        for field, errors in form.errors.items():
            messages.error(request, f"{field.capitalize()}: {errors[0]}")
    else:
        try:
            result = apply(user, action, form)
        except IntegrityError:
            messages.error(
                request,
                "Duplicate email, checkout or payment reference. No changes made.",
            )
        except ValidationError as error:
            messages.error(request, error.messages[0])
        else:
            if result:
                messages.success(request, result)
            else:
                messages.error(
                    request, "Wrong PIN. Five failed attempts freeze the card."
                )
    return redirect("/app/")


@never_cache
@login_required
def export(request):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="digipay.csv"'
    writer = csv.writer(response)
    writer.writerow(
        ["ID", "Time (IST)", "Type", "Student ID", "Shop ID", "INR", "Details"]
    )
    for item in filtered(history(request.user), request.GET).iterator():
        writer.writerow(
            [
                item.pk,
                timezone.localtime(item.created).isoformat(),
                item.kind,
                item.student_id,
                item.shop_id,
                Decimal(item.amount) / 100,
                "'"
                + (
                    item.note
                    if item.kind in ("sale", "refund")
                    else "Ending " + item.note[-4:]
                ),
            ]
        )
    return response

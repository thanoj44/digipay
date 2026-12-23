"""Visitor-owned demo tenants. No demo identity receives staff permissions."""

import uuid
from functools import lru_cache

from django.conf import settings
from django.contrib.auth import login
from django.contrib.auth.hashers import make_password
from django.contrib.auth.views import LoginView
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST

from .management.commands.demo import Command
from .models import User


@lru_cache(maxsize=1)
def sample_pin():
    return make_password("654321")


def enabled():
    return settings.TEMPORARY_PREVIEW or not settings.PRODUCTION


def accounts(school):
    return User.objects.filter(
        school__workspace=school.workspace,
        school__is_demo=True,
        is_staff=False,
        is_superuser=False,
        is_active=True,
    )


@transaction.atomic
def enter(request, role, target=None):
    if not enabled() or role not in ("manager", "shop", "parent", "operator"):
        raise Http404
    school = request.user.school if request.user.is_authenticated else None
    if request.user.is_authenticated and not (
        school and school.workspace and school.is_demo
    ):
        raise PermissionDenied
    if not school:
        if target:
            raise PermissionDenied
        school = Command.seed(workspace=uuid.uuid4(), pin_hash=sample_pin())

    options = accounts(school).filter(role=role)
    if target:
        if not target.isdecimal() or len(target) > 18:
            raise Http404
        account = get_object_or_404(options, pk=int(target))
    elif role == "operator":
        account = get_object_or_404(options)
    else:
        account = options.filter(school=school).order_by("id").first()
        if not account:
            raise Http404
    login(request, account, backend="django.contrib.auth.backends.ModelBackend")
    return redirect("/schools/" if role == "operator" else "/app/")


@require_POST
def demo_login(request):
    return enter(request, request.POST.get("role"), request.POST.get("target"))


class SignIn(LoginView):
    def form_valid(self, form):
        user = form.get_user()
        if user.school_id and user.school.is_demo:
            if user.school.workspace:
                raise PermissionDenied
            return enter(self.request, user.role)
        return super().form_valid(form)

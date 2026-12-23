from django.contrib import admin
from django.contrib.auth import views as auth
from django.urls import path
from django.views.generic import TemplateView

from wallet import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", TemplateView.as_view(template_name="home.html")),
    path("health/", views.health),
    path(
        "login/",
        auth.LoginView.as_view(
            template_name="form.html", authentication_form=views.Login
        ),
    ),
    path("logout/", auth.LogoutView.as_view()),
    path("demo/", views.demo_login),
    path("password/", views.ChangePassword.as_view()),
    path("signup/", views.signup),
    path("app/", views.dashboard),
    path("app/export/", views.export),
    path("app/<str:action>/", views.submit),
]

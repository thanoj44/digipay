from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import School, User


@admin.register(School)
class SchoolAdmin(admin.ModelAdmin):
    list_display = [
        "id",
        "name",
        "billing_email",
        "created",
        "invoice_requested",
        "paid",
        "suspended",
        "through",
    ]
    search_fields = ["name"]
    list_filter = ["invoice_requested", "paid", "suspended", "is_demo"]

    def billing_email(self, obj):
        return (
            obj.user_set.filter(role="manager").values_list("email", flat=True).first()
        )

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(User)
class AccountAdmin(UserAdmin):
    list_display = ["username", "school", "role", "is_active"]
    readonly_fields = ["school", "role"]
    fieldsets = UserAdmin.fieldsets + (("Membership", {"fields": ("school", "role")}),)

    def has_delete_permission(self, request, obj=None):
        return False

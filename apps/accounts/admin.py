from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = (
        "email",
        "username",
        "role",
        "organization",
        "is_active",
        "is_staff",
    )
    list_filter = ("role", "is_active", "is_staff", "organization")
    search_fields = ("email", "username", "first_name", "last_name")
    readonly_fields = ("uuid", "created_at", "updated_at")
    ordering = ("email",)
    fieldsets = BaseUserAdmin.fieldsets + (
        (
            "HRMS Profile",
            {
                "fields": (
                    "uuid",
                    "role",
                    "organization",
                    "is_email_verified",
                    "created_at",
                    "updated_at",
                )
            },
        ),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "email",
                    "username",
                    "first_name",
                    "last_name",
                    "role",
                    "organization",
                    "password1",
                    "password2",
                ),
            },
        ),
    )

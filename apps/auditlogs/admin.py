from django.contrib import admin

from apps.auditlogs.models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = (
        "action",
        "resource_type",
        "resource_uuid",
        "actor",
        "organization",
        "ip_address",
        "created_at",
    )
    list_filter = ("action", "resource_type", "organization", "created_at")
    search_fields = ("action", "resource_type", "resource_uuid", "actor__email")
    readonly_fields = (
        "uuid",
        "organization",
        "actor",
        "action",
        "resource_type",
        "resource_uuid",
        "details",
        "ip_address",
        "created_at",
    )


from django.contrib import admin

from .models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "recipient",
        "notification_type",
        "source",
        "email_status",
        "is_read",
        "created_at",
    )

    list_filter = (
        "notification_type",
        "source",
        "email_status",
        "is_read",
        "created_at",
    )

    search_fields = (
        "title",
        "message",
        "recipient__email",
        "recipient__username",
    )

    readonly_fields = (
        "uuid",
        "created_at",
        "updated_at",
        "email_sent_at",
    )

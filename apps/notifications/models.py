
import uuid

from django.conf import settings
from django.db import models

from apps.organization.models import Organization


class Notification(models.Model):

    class NotificationType(models.TextChoices):
        LEAVE = "LEAVE", "Leave"
        ATTENDANCE = "ATTENDANCE", "Attendance"
        EMPLOYEE = "EMPLOYEE", "Employee"
        ANNOUNCEMENT = "ANNOUNCEMENT", "Announcement"
        GENERAL = "GENERAL", "General"

    class Source(models.TextChoices):
        AUTOMATIC = "AUTOMATIC", "Automatic"
        MANUAL = "MANUAL", "Manual"

    class EmailStatus(models.TextChoices):
        PENDING = "PENDING", "Pending"
        SENT = "SENT", "Sent"
        FAILED = "FAILED", "Failed"
        SKIPPED = "SKIPPED", "Skipped"

    # -------------------------------------------------------------------------
    # Identity
    # -------------------------------------------------------------------------

    uuid = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )

    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="notifications",
        null=True,
        blank=True,
    )

    # -------------------------------------------------------------------------
    # Notification Content
    # -------------------------------------------------------------------------

    title = models.CharField(
        max_length=255,
    )

    message = models.TextField()

    notification_type = models.CharField(
        max_length=20,
        choices=NotificationType.choices,
        default=NotificationType.GENERAL,
    )

    source = models.CharField(
        max_length=20,
        choices=Source.choices,
        default=Source.AUTOMATIC,
    )

    # -------------------------------------------------------------------------
    # Delivery Channels
    # -------------------------------------------------------------------------

    in_app_enabled = models.BooleanField(
        default=True,
    )

    email_enabled = models.BooleanField(
        default=False,
    )

    # -------------------------------------------------------------------------
    # In-App Read Tracking
    # -------------------------------------------------------------------------

    is_read = models.BooleanField(
        default=False,
    )

    read_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    # -------------------------------------------------------------------------
    # Email Delivery Tracking
    # -------------------------------------------------------------------------

    email_status = models.CharField(
        max_length=20,
        choices=EmailStatus.choices,
        default=EmailStatus.SKIPPED,
    )

    email_sent_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    email_error = models.TextField(
        blank=True,
    )

    # -------------------------------------------------------------------------
    # Audit
    # -------------------------------------------------------------------------

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        db_table = "notifications"
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["recipient", "in_app_enabled", "is_read", "-created_at"],
                name="notif_recip_app_read_idx",
            ),
        ]

    def __str__(self):
        return f"{self.title} - {self.recipient.email}"

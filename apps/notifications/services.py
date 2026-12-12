
import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User

from .models import Notification


logger = logging.getLogger(__name__)


class NotificationService:

    @staticmethod
    def send_notification_email(*, notification):
        """
        Send an email for an existing notification.
        """

        if not notification.email_enabled:
            notification.email_status = (
                Notification.EmailStatus.SKIPPED
            )
            notification.save(
                update_fields=["email_status", "updated_at"]
            )
            return notification

        recipient = notification.recipient

        if not recipient.is_email_verified:
            notification.email_status = (
                Notification.EmailStatus.SKIPPED
            )
            notification.email_error = (
                "Recipient email address is not verified."
            )
            notification.save(
                update_fields=[
                    "email_status",
                    "email_error",
                    "updated_at",
                ]
            )
            return notification

        notification.email_status = (
            Notification.EmailStatus.PENDING
        )
        notification.email_error = ""
        notification.save(
            update_fields=[
                "email_status",
                "email_error",
                "updated_at",
            ]
        )


        try:
            sent_count = send_mail(
                subject=notification.title,
                message=notification.message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[recipient.email],
                fail_silently=False,
            )

            if sent_count != 1:
                raise RuntimeError(
                    "Email backend did not send the notification email."
                )

            notification.email_status = (
                Notification.EmailStatus.SENT
            )
            notification.email_sent_at = timezone.now()
            notification.email_error = ""

        except Exception as exc:
            logger.exception(
                "Notification email delivery failed. "
                "Notification UUID: %s",
                notification.uuid,
            )

            notification.email_status = (
                Notification.EmailStatus.FAILED
            )
            notification.email_error = str(exc)[:2000]


        notification.save(
            update_fields=[
                "email_status",
                "email_sent_at",
                "email_error",
                "updated_at",
            ]
        )

        return notification

    @staticmethod
    @transaction.atomic
    def create_notification(
        *,
        recipient,
        title,
        message,
        notification_type=Notification.NotificationType.GENERAL,
        source=Notification.Source.AUTOMATIC,
        in_app_enabled=True,
        email_enabled=False,
        organization=None,
    ):
        """
        Create a notification for one recipient.
        """

        if not in_app_enabled and not email_enabled:
            raise ValueError(
                "At least one notification channel must be enabled."
            )

        if not isinstance(recipient, User):
            raise ValueError("Invalid notification recipient.")

        if recipient.organization_id is None:
            if organization is not None:
                raise ValueError(
                    "Recipient is not associated with an organization."
                )
        elif organization is None:
            organization = recipient.organization
        elif organization.pk != recipient.organization_id:
            raise ValueError(
                "Recipient does not belong to this organization."
            )

        notification = Notification.objects.create(
            recipient=recipient,
            organization=organization,
            title=title,
            message=message,
            notification_type=notification_type,
            source=source,
            in_app_enabled=in_app_enabled,
            email_enabled=email_enabled,
            email_status=(
                Notification.EmailStatus.PENDING
                if email_enabled
                else Notification.EmailStatus.SKIPPED
            ),
        )

        if email_enabled:
            transaction.on_commit(
                lambda notification_id=notification.pk:
                NotificationService._send_notification_email_by_id(
                    notification_id=notification_id
                )
            )

        return notification

    @staticmethod
    @transaction.atomic
    def create_bulk_notifications(
        *,
        recipients,
        title,
        message,
        notification_type=Notification.NotificationType.GENERAL,
        source=Notification.Source.MANUAL,
        in_app_enabled=True,
        email_enabled=False,
        organization=None,
    ):
        """
        Create separate notification records for multiple recipients.
        """
        if not in_app_enabled and not email_enabled:
            raise ValueError(
                "At least one notification channel must be enabled."
            )

        to_create = []
        email_status = (
            Notification.EmailStatus.PENDING
            if email_enabled
            else Notification.EmailStatus.SKIPPED
        )

        for recipient in recipients:
            if not isinstance(recipient, User):
                raise ValueError("Invalid notification recipient.")

            resolved_org = organization
            if recipient.organization_id is None:
                if resolved_org is not None:
                    raise ValueError(
                        "Recipient is not associated with an organization."
                    )
            elif resolved_org is None:
                resolved_org = recipient.organization
            elif resolved_org.pk != recipient.organization_id:
                raise ValueError(
                    "Recipient does not belong to this organization."
                )

            to_create.append(
                Notification(
                    recipient=recipient,
                    organization=resolved_org,
                    title=title,
                    message=message,
                    notification_type=notification_type,
                    source=source,
                    in_app_enabled=in_app_enabled,
                    email_enabled=email_enabled,
                    email_status=email_status,
                )
            )

        notifications = Notification.objects.bulk_create(to_create)

        if email_enabled and notifications:
            ids = [item.pk for item in notifications]
            transaction.on_commit(
                lambda notification_ids=ids: [
                    NotificationService._send_notification_email_by_id(
                        notification_id=nid
                    )
                    for nid in notification_ids
                ]
            )

        return notifications

    @staticmethod
    def mark_as_read(*, notification):
        if not notification.is_read:
            notification.is_read = True
            notification.read_at = timezone.now()

            notification.save(
                update_fields=[
                    "is_read",
                    "read_at",
                    "updated_at",
                ]
            )

        return notification

    @staticmethod
    def mark_all_as_read(*, queryset):
        return queryset.filter(
            is_read=False
        ).update(
            is_read=True,
            read_at=timezone.now(),
            updated_at=timezone.now(),
        )

    @staticmethod
    def _send_notification_email_by_id(*, notification_id):
        try:
            notification = Notification.objects.select_related(
                "recipient"
            ).get(pk=notification_id)

            NotificationService.send_notification_email(
                notification=notification
            )

        except Notification.DoesNotExist:
            logger.error(
                "Notification not found for email delivery: %s",
                notification_id,
            )

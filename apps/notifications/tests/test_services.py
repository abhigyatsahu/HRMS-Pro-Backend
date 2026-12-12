
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

from apps.notifications.models import Notification
from apps.notifications.services import NotificationService

from .factories import (
    create_organization,
    create_user,
)


class NotificationServiceTests(TestCase):

    def setUp(self):
        self.organization = create_organization()

        self.user = create_user(
            organization=self.organization,
            email="employee1@test.com",
            username="employee1",
        )

        self.second_user = create_user(
            organization=self.organization,
            email="employee2@test.com",
            username="employee2",
        )

        self.other_organization = create_organization(
            code="NOTIF-ORG-2",
            name="Another Organization",
        )

    def test_create_notification(self):
        notification = NotificationService.create_notification(
            recipient=self.user,
            title="Test Notification",
            message="Testing notification creation.",
        )

        self.assertEqual(notification.recipient, self.user)
        self.assertEqual(
            notification.organization,
            self.organization,
        )
        self.assertEqual(
            notification.source,
            Notification.Source.AUTOMATIC,
        )
        self.assertTrue(notification.in_app_enabled)
        self.assertFalse(notification.email_enabled)

    def test_organization_is_assigned_from_recipient(self):
        notification = NotificationService.create_notification(
            recipient=self.user,
            title="Organization Test",
            message="Testing organization assignment.",
        )

        self.assertEqual(
            notification.organization_id,
            self.user.organization_id,
        )

    def test_reject_cross_organization_assignment(self):
        with self.assertRaises(ValueError):
            NotificationService.create_notification(
                recipient=self.user,
                organization=self.other_organization,
                title="Invalid Notification",
                message="Testing organization validation.",
            )

        self.assertEqual(Notification.objects.count(), 0)

    def test_reject_organization_for_user_without_organization(self):
        user_without_organization = create_user(
            email="globaluser@test.com",
            username="globaluser",
            organization=None,
        )

        with self.assertRaises(ValueError):
            NotificationService.create_notification(
                recipient=user_without_organization,
                organization=self.organization,
                title="Invalid Notification",
                message="Testing missing organization.",
            )

        self.assertEqual(Notification.objects.count(), 0)

    def test_create_bulk_notifications(self):
        notifications = NotificationService.create_bulk_notifications(
            recipients=[self.user, self.second_user],
            title="Bulk Announcement",
            message="This is a bulk notification.",
            source=Notification.Source.MANUAL,
        )

        self.assertEqual(len(notifications), 2)
        self.assertEqual(Notification.objects.count(), 2)

        self.assertEqual(
            notifications[0].recipient,
            self.user,
        )

        self.assertEqual(
            notifications[1].recipient,
            self.second_user,
        )

        self.assertNotEqual(
            notifications[0].uuid,
            notifications[1].uuid,
        )

    def test_email_disabled_sets_skipped_status(self):
        notification = NotificationService.create_notification(
            recipient=self.user,
            title="In-App Notification",
            message="No email should be sent.",
            email_enabled=False,
        )

        self.assertEqual(
            notification.email_status,
            Notification.EmailStatus.SKIPPED,
        )

    def test_unverified_email_is_skipped(self):
        unverified_user = create_user(
            organization=self.organization,
            email="unverified@test.com",
            username="unverified",
            is_email_verified=False,
        )

        with self.captureOnCommitCallbacks(execute=True):
            notification = NotificationService.create_notification(
                recipient=unverified_user,
                title="Email Verification Test",
                message="Testing unverified email.",
                email_enabled=True,
            )

        notification.refresh_from_db()

        self.assertEqual(
            notification.email_status,
            Notification.EmailStatus.SKIPPED,
        )

        self.assertIn(
            "not verified",
            notification.email_error,
        )

    @patch("apps.notifications.services.send_mail")
    def test_email_successfully_sent(self, mock_send_mail):
        mock_send_mail.return_value = 1

        with self.captureOnCommitCallbacks(execute=True):
            notification = NotificationService.create_notification(
                recipient=self.user,
                title="Email Test",
                message="Testing successful email delivery.",
                email_enabled=True,
            )

        notification.refresh_from_db()

        self.assertEqual(
            notification.email_status,
            Notification.EmailStatus.SENT,
        )

        self.assertIsNotNone(notification.email_sent_at)
        self.assertEqual(notification.email_error, "")

        mock_send_mail.assert_called_once()

    @patch("apps.notifications.services.send_mail")
    def test_email_zero_return_marks_failed(self, mock_send_mail):
        mock_send_mail.return_value = 0

        with self.captureOnCommitCallbacks(execute=True):
            notification = NotificationService.create_notification(
                recipient=self.user,
                title="Email Test",
                message="Testing zero email delivery.",
                email_enabled=True,
            )

        notification.refresh_from_db()

        self.assertEqual(
            notification.email_status,
            Notification.EmailStatus.FAILED,
        )

        self.assertIn(
            "did not send",
            notification.email_error,
        )

    @patch("apps.notifications.services.send_mail")
    def test_email_exception_marks_failed(self, mock_send_mail):
        mock_send_mail.side_effect = Exception(
            "SMTP connection failed."
        )

        with self.captureOnCommitCallbacks(execute=True):
            notification = NotificationService.create_notification(
                recipient=self.user,
                title="Email Failure Test",
                message="Testing email failure handling.",
                email_enabled=True,
            )

        notification.refresh_from_db()

        self.assertEqual(
            notification.email_status,
            Notification.EmailStatus.FAILED,
        )

        self.assertIn(
            "SMTP connection failed",
            notification.email_error,
        )

        self.assertTrue(
            Notification.objects.filter(
                pk=notification.pk
            ).exists()
        )

    def test_mark_notification_as_read(self):
        notification = NotificationService.create_notification(
            recipient=self.user,
            title="Read Test",
            message="Testing read status.",
        )

        notification = NotificationService.mark_as_read(
            notification=notification,
        )

        self.assertTrue(notification.is_read)
        self.assertIsNotNone(notification.read_at)

    def test_mark_all_notifications_as_read(self):
        NotificationService.create_notification(
            recipient=self.user,
            title="Notification 1",
            message="First notification.",
        )

        NotificationService.create_notification(
            recipient=self.user,
            title="Notification 2",
            message="Second notification.",
        )

        NotificationService.create_notification(
            recipient=self.second_user,
            title="Other User Notification",
            message="Should remain unread.",
        )

        queryset = Notification.objects.filter(
            recipient=self.user,
            is_read=False,
        )

        updated_count = NotificationService.mark_all_as_read(
            queryset=queryset,
        )

        self.assertEqual(updated_count, 2)

        self.assertEqual(
            Notification.objects.filter(
                recipient=self.user,
                is_read=True,
            ).count(),
            2,
        )

        self.assertEqual(
            Notification.objects.filter(
                recipient=self.second_user,
                is_read=False,
            ).count(),
            1,
        )

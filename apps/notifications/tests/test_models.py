
from django.test import TestCase

from apps.notifications.models import Notification

from .factories import (
    create_organization,
    create_user,
)


class NotificationModelTests(TestCase):

    def setUp(self):
        self.organization = create_organization()
        self.user = create_user(
            organization=self.organization,
        )

    def test_notification_creation(self):
        notification = Notification.objects.create(
            recipient=self.user,
            organization=self.organization,
            title="Test Notification",
            message="This is a test notification.",
        )

        self.assertIsNotNone(notification.uuid)
        self.assertEqual(notification.recipient, self.user)
        self.assertEqual(
            notification.organization,
            self.organization,
        )
        self.assertFalse(notification.is_read)

    def test_notification_default_values(self):
        notification = Notification.objects.create(
            recipient=self.user,
            organization=self.organization,
            title="Default Test",
            message="Testing default values.",
        )

        self.assertTrue(notification.in_app_enabled)
        self.assertFalse(notification.email_enabled)
        self.assertFalse(notification.is_read)

        self.assertEqual(
            notification.notification_type,
            Notification.NotificationType.GENERAL,
        )

        self.assertEqual(
            notification.source,
            Notification.Source.AUTOMATIC,
        )

        self.assertEqual(
            notification.email_status,
            Notification.EmailStatus.SKIPPED,
        )

    def test_notification_string_representation(self):
        notification = Notification.objects.create(
            recipient=self.user,
            organization=self.organization,
            title="Welcome",
            message="Welcome to HRMS.",
        )

        self.assertEqual(
            str(notification),
            f"Welcome - {self.user.email}",
        )

    def test_email_enabled_notification_can_be_pending(self):
        notification = Notification.objects.create(
            recipient=self.user,
            organization=self.organization,
            title="Email Test",
            message="Testing email status.",
            email_enabled=True,
            email_status=Notification.EmailStatus.PENDING,
        )

        self.assertEqual(
            notification.email_status,
            Notification.EmailStatus.PENDING,
        )


from django.test import TestCase
from django.urls import reverse

from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.notifications.models import Notification

from .factories import (
    create_organization,
    create_user,
)


class NotificationAPITests(TestCase):

    def setUp(self):
        self.client = APIClient()

        self.organization = create_organization()

        self.other_organization = create_organization(
            code="NOTIF-ORG-2",
            name="Another Organization",
        )

        self.admin = create_user(
            organization=self.organization,
            email="admin@test.com",
            username="admin",
            role=User.Role.ADMIN,
        )

        self.employee = create_user(
            organization=self.organization,
            email="employee@test.com",
            username="employee",
        )

        self.second_employee = create_user(
            organization=self.organization,
            email="employee2@test.com",
            username="employee2",
        )

        self.other_employee = create_user(
            organization=self.other_organization,
            email="other@test.com",
            username="other",
        )

    def create_notification(
        self,
        recipient,
        title="Test Notification",
        in_app_enabled=True,
        is_read=False,
        notification_type=Notification.NotificationType.GENERAL,
    ):
        return Notification.objects.create(
            recipient=recipient,
            organization=recipient.organization,
            title=title,
            message="Testing notification API.",
            in_app_enabled=in_app_enabled,
            notification_type=notification_type,
            is_read=is_read,
        )

    def test_unauthenticated_user_cannot_list_notifications(self):
        response = self.client.get(
            reverse("notification-list")
        )

        self.assertEqual(response.status_code, 401)

    def test_user_can_list_own_notifications(self):
        self.create_notification(self.employee)
        self.create_notification(self.second_employee)

        self.client.force_authenticate(user=self.employee)

        response = self.client.get(
            reverse("notification-list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["data"]["items"]), 1)

    def test_email_only_notification_not_listed(self):
        self.create_notification(
            self.employee,
            in_app_enabled=False,
        )

        self.client.force_authenticate(user=self.employee)

        response = self.client.get(
            reverse("notification-list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["data"]["items"]), 0)

    def test_user_cannot_view_another_users_notification(self):
        notification = self.create_notification(
            self.second_employee
        )

        self.client.force_authenticate(user=self.employee)

        response = self.client.get(
            reverse(
                "notification-detail",
                kwargs={"uuid": notification.uuid},
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_user_can_view_own_notification(self):
        notification = self.create_notification(
            self.employee
        )

        self.client.force_authenticate(user=self.employee)

        response = self.client.get(
            reverse(
                "notification-detail",
                kwargs={"uuid": notification.uuid},
            )
        )

        self.assertEqual(response.status_code, 200)

    def test_mark_notification_as_read(self):
        notification = self.create_notification(
            self.employee
        )

        self.client.force_authenticate(user=self.employee)

        response = self.client.post(
            reverse(
                "notification-mark-read",
                kwargs={"uuid": notification.uuid},
            )
        )

        notification.refresh_from_db()

        self.assertEqual(response.status_code, 200)
        self.assertTrue(notification.is_read)
        self.assertIsNotNone(notification.read_at)

    def test_mark_all_notifications_as_read(self):
        first = self.create_notification(self.employee)
        second = self.create_notification(self.employee)

        other = self.create_notification(self.second_employee)

        self.client.force_authenticate(user=self.employee)

        response = self.client.post(
            reverse("notification-mark-all-read")
        )

        first.refresh_from_db()
        second.refresh_from_db()
        other.refresh_from_db()

        self.assertEqual(response.status_code, 200)
        self.assertTrue(first.is_read)
        self.assertTrue(second.is_read)
        self.assertFalse(other.is_read)

    def test_filter_unread_notifications(self):
        self.create_notification(
            self.employee,
            title="Unread",
            is_read=False,
        )

        self.create_notification(
            self.employee,
            title="Read",
            is_read=True,
        )

        self.client.force_authenticate(user=self.employee)

        response = self.client.get(
            reverse("notification-list"),
            {"is_read": "false"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["data"]["items"]), 1)
        self.assertEqual(
            response.data["data"]["items"][0]["title"],
            "Unread",
        )

    def test_invalid_read_filter_returns_400(self):
        self.client.force_authenticate(user=self.employee)

        response = self.client.get(
            reverse("notification-list"),
            {"is_read": "invalid"},
        )

        self.assertEqual(response.status_code, 400)

    def test_filter_notifications_by_type(self):
        self.create_notification(
            self.employee,
            notification_type=Notification.NotificationType.LEAVE,
        )

        self.create_notification(
            self.employee,
            notification_type=Notification.NotificationType.ATTENDANCE,
        )

        self.client.force_authenticate(user=self.employee)

        response = self.client.get(
            reverse("notification-list"),
            {"notification_type": "LEAVE"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["data"]["items"]), 1)
        self.assertEqual(
            response.data["data"]["items"][0]["notification_type"],
            "LEAVE",
        )

    def test_employee_cannot_create_manual_notification(self):
        self.client.force_authenticate(user=self.employee)

        response = self.client.post(
            reverse("notification-create"),
            {
                "recipient_uuids": [str(self.second_employee.uuid)],
                "title": "Announcement",
                "message": "Important announcement.",
                "in_app_enabled": True,
                "email_enabled": False,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 403)

    def test_admin_can_create_manual_notification(self):
        self.client.force_authenticate(user=self.admin)

        response = self.client.post(
            reverse("notification-create"),
            {
                "recipient_uuids": [
                    str(self.employee.uuid),
                    str(self.second_employee.uuid),
                ],
                "title": "HR Announcement",
                "message": "Please update your profile.",
                "notification_type": "ANNOUNCEMENT",
                "in_app_enabled": True,
                "email_enabled": False,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)

        self.assertEqual(
            Notification.objects.filter(
                source=Notification.Source.MANUAL
            ).count(),
            2,
        )

    def test_admin_cannot_send_to_another_organization(self):
        self.client.force_authenticate(user=self.admin)

        response = self.client.post(
            reverse("notification-create"),
            {
                "recipient_uuids": [
                    str(self.other_employee.uuid)
                ],
                "title": "Announcement",
                "message": "Cross-organization test.",
                "in_app_enabled": True,
                "email_enabled": False,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        self.assertEqual(
            Notification.objects.filter(
                source=Notification.Source.MANUAL
            ).count(),
            0,
        )

    def test_admin_cannot_create_notification_without_organization(self):
        admin_without_organization = create_user(
            organization=None,
            email="globaladmin@test.com",
            username="globaladmin",
            role=User.Role.ADMIN,
        )

        self.client.force_authenticate(
            user=admin_without_organization
        )

        response = self.client.post(
            reverse("notification-create"),
            {
                "recipient_uuids": [
                    str(self.employee.uuid)
                ],
                "title": "Announcement",
                "message": "Organization validation test.",
                "in_app_enabled": True,
                "email_enabled": False,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 403)

    def test_unread_count_and_delete_notification(self):
        first = self.create_notification(self.employee, is_read=False)
        self.create_notification(self.employee, is_read=True)

        self.client.force_authenticate(user=self.employee)

        count_resp = self.client.get(reverse("notification-unread-count"))
        self.assertEqual(count_resp.status_code, 200)
        self.assertEqual(count_resp.data["data"]["unread_count"], 1)

        delete_resp = self.client.delete(
            reverse("notification-detail", kwargs={"uuid": first.uuid})
        )
        self.assertEqual(delete_resp.status_code, 200)
        self.assertFalse(Notification.objects.filter(uuid=first.uuid).exists())

        count_after = self.client.get(reverse("notification-unread-count"))
        self.assertEqual(count_after.data["data"]["unread_count"], 0)

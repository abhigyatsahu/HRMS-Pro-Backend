from datetime import date, timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

from apps.attendance.models import Attendance
from apps.attendance.services import AttendanceService

from .factories import (
    create_attendance,
    create_branch,
    create_department,
    create_designation,
    create_employee,
    create_organization,
)
from django.contrib.auth import get_user_model
from django.db import transaction
from apps.attendance.tests.factories import (
    create_shift,
    create_attendance_config,
)
from apps.notifications.models import Notification
User = get_user_model()
class AttendanceServiceTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.organization = create_organization()
        cls.branch = create_branch(cls.organization)
        cls.department = create_department(cls.organization)
        cls.designation = create_designation(cls.organization)
        cls.shift = create_shift(
            cls.organization,
        )

        cls.attendance_config = create_attendance_config(
            organization=cls.organization,
            default_shift=cls.shift,
            working_days=[
                "MON",
                "TUE",
                "WED",
                "THU",
                "FRI",
                "SAT",
                "SUN",
            ],
        )
        cls.employee = create_employee(
            cls.organization,
            cls.branch,
            cls.department,
            cls.designation,
        )

    def link_employee_user(self):
        user = User.objects.create_user(
            username="attendance_employee",
            email="attendance.employee@test.com",
            password="TestPassword123!",
            role="EMPLOYEE",
            organization=self.organization,
            is_email_verified=True,
        )

        self.employee.user = user
        self.employee.save(update_fields=["user"])

        return user

    def test_create_attendance(self):
        attendance = AttendanceService.create_attendance(
            validated_data={
                "employee": self.employee,
                "attendance_date": date(2026, 3, 1),
                "status": "PRESENT",
            }
        )

        self.assertIsNotNone(attendance.pk)
        self.assertEqual(
            attendance.employee,
            self.employee,
        )
        self.assertEqual(
            attendance.status,
            "PRESENT",
        )

    def test_update_attendance(self):
        attendance = create_attendance(
            self.employee,
            date(2026, 3, 2),
        )

        updated = AttendanceService.update_attendance(
            attendance=attendance,
            validated_data={
                "status": "HALF_DAY",
                "remarks": "Left early.",
            },
        )

        self.assertEqual(
            updated.status,
            "HALF_DAY",
        )
        self.assertEqual(
            updated.remarks,
            "Left early.",
        )

    def test_delete_attendance(self):
        attendance = create_attendance(
            self.employee,
            date(2026, 3, 3),
        )

        AttendanceService.delete_attendance(
            attendance=attendance
        )

        deleted = Attendance.all_objects.get(
            pk=attendance.pk
        )

        self.assertTrue(deleted.is_deleted)

        self.assertFalse(
            Attendance.objects.filter(
                pk=attendance.pk
            ).exists()
        )

    def test_restore_attendance(self):
        attendance = create_attendance(
            self.employee,
            date(2026, 3, 4),
        )

        AttendanceService.delete_attendance(
            attendance=attendance
        )

        AttendanceService.restore_attendance(
            attendance=attendance
        )

        restored = Attendance.objects.get(
            pk=attendance.pk
        )

        self.assertFalse(restored.is_deleted)
        self.assertIsNone(restored.deleted_at)

    @patch(
        "apps.attendance.services.attendance.timezone.now"
    )
    def test_check_in_creates_attendance(
        self,
        mock_now,
    ):
        check_in_time = timezone.make_aware(
            timezone.datetime(
                2026,
                3,
                5,
                9,
                0,
            )
        )

        mock_now.return_value = check_in_time

        attendance = AttendanceService.check_in(
            employee=self.employee,
            attendance_date=date(2026, 3, 5),
        )

        self.assertEqual(
            attendance.employee,
            self.employee,
        )

        self.assertEqual(
            attendance.check_in,
            check_in_time,
        )

        self.assertEqual(
            attendance.status,
            "PRESENT",
        )

    @patch(
        "apps.attendance.services.attendance.timezone.now"
    )
    def test_check_in_does_not_create_duplicate(
        self,
        mock_now,
    ):
        check_in_time = timezone.make_aware(
            timezone.datetime(
                2026,
                3,
                6,
                9,
                0,
            )
        )

        mock_now.return_value = check_in_time

        first = AttendanceService.check_in(
            employee=self.employee,
            attendance_date=date(2026, 3, 6),
        )

        with self.assertRaises(ValueError):
            AttendanceService.check_in(
                employee=self.employee,
                attendance_date=date(2026, 3, 6),
            )

        self.assertEqual(
            Attendance.objects.filter(
                employee=self.employee,
                attendance_date=date(2026, 3, 6),
            ).count(),
            1,
        )

    def test_check_out_requires_check_in(self):
        create_attendance(
            self.employee,
            date(2026, 3, 7),
        )

        with self.assertRaisesMessage(
            ValueError,
            "Employee must check in before checking out.",
        ):
            AttendanceService.check_out(
                employee=self.employee,
                attendance_date=date(2026, 3, 7),
            )

    @patch(
        "apps.attendance.services.attendance.timezone.now"
    )
    def test_check_out_calculates_work_duration(
        self,
        mock_now,
    ):
        check_in_time = timezone.make_aware(
            timezone.datetime(
                2026,
                3,
                8,
                9,
                0,
            )
        )

        check_out_time = timezone.make_aware(
            timezone.datetime(
                2026,
                3,
                8,
                18,
                0,
            )
        )

        mock_now.return_value = check_in_time

        attendance = AttendanceService.check_in(
            employee=self.employee,
            attendance_date=date(2026, 3, 8),
        )

        mock_now.return_value = check_out_time

        attendance = AttendanceService.check_out(
            employee=self.employee,
            attendance_date=date(2026, 3, 8),
        )

        self.assertEqual(
            attendance.check_in,
            check_in_time,
        )

        self.assertEqual(
            attendance.check_out,
            check_out_time,
        )

        self.assertEqual(
            attendance.work_duration,
            timedelta(hours=9),
        )

    @patch(
        "apps.attendance.services.attendance.timezone.now"
    )
    def test_check_out_cannot_be_done_twice(
        self,
        mock_now,
    ):
        check_in_time = timezone.make_aware(
            timezone.datetime(
                2026,
                3,
                9,
                9,
                0,
            )
        )

        check_out_time = timezone.make_aware(
            timezone.datetime(
                2026,
                3,
                9,
                18,
                0,
            )
        )

        mock_now.return_value = check_in_time

        AttendanceService.check_in(
            employee=self.employee,
            attendance_date=date(2026, 3, 9),
        )

        mock_now.return_value = check_out_time

        AttendanceService.check_out(
            employee=self.employee,
            attendance_date=date(2026, 3, 9),
        )

        with self.assertRaisesMessage(
            ValueError,
            "Employee has already checked out for this date.",
        ):
            AttendanceService.check_out(
                employee=self.employee,
                attendance_date=date(2026, 3, 9),
            )

    def test_create_attendance_notifies_employee(self):
        user = self.link_employee_user()

        with self.captureOnCommitCallbacks(execute=True):
            attendance = AttendanceService.create_attendance(
                validated_data={
                    "employee": self.employee,
                    "attendance_date": date(2026, 3, 10),
                    "status": "PRESENT",
                }
            )

        notification = Notification.objects.get(
            recipient=user,
            title="Attendance Recorded",
        )

        self.assertEqual(
            notification.notification_type,
            Notification.NotificationType.ATTENDANCE,
        )
        self.assertIn(
            str(attendance.attendance_date),
            notification.message,
        )

    def test_update_attendance_notifies_employee(self):
        user = self.link_employee_user()

        attendance = create_attendance(
            self.employee,
            date(2026, 3, 11),
        )

        with self.captureOnCommitCallbacks(execute=True):
            AttendanceService.update_attendance(
                attendance=attendance,
                validated_data={
                    "status": "HALF_DAY",
                    "remarks": "Left early.",
                },
            )

        notification = Notification.objects.get(
            recipient=user,
            title="Attendance Updated",
        )

        self.assertIn("HALF_DAY", notification.message)

    def test_check_in_notifies_employee(self):
        user = self.link_employee_user()

        with self.captureOnCommitCallbacks(execute=True):
            attendance = AttendanceService.check_in(
                employee=self.employee,
                attendance_date=date(2026, 3, 12),
            )

        notification = Notification.objects.get(
            recipient=user,
            title="Attendance Check-in Successful",
        )

        self.assertIn(
            str(attendance.attendance_date),
            notification.message,
        )

    def test_check_out_notifies_employee(self):
        user = self.link_employee_user()

        check_in_time = timezone.now() - timedelta(hours=8)

        create_attendance(
            self.employee,
            date(2026, 3, 13),
            check_in=check_in_time,
        )

        with self.captureOnCommitCallbacks(execute=True):
            attendance = AttendanceService.check_out(
                employee=self.employee,
                attendance_date=date(2026, 3, 13),
            )

        notification = Notification.objects.get(
            recipient=user,
            title="Attendance Check-out Successful",
        )

        self.assertIn(
            str(attendance.attendance_date),
            notification.message,
        )

    def test_attendance_without_linked_user_does_not_notify(self):
        with self.captureOnCommitCallbacks(execute=True):
            AttendanceService.check_in(
                employee=self.employee,
                attendance_date=date(2026, 3, 14),
            )

        self.assertFalse(
            Notification.objects.filter(
                notification_type=(
                    Notification.NotificationType.ATTENDANCE
                ),
            ).exists()
        )

    def test_rolled_back_attendance_does_not_create_notification(self):
        user = self.link_employee_user()

        with self.captureOnCommitCallbacks(execute=True):
            with self.assertRaises(RuntimeError):
                with transaction.atomic():
                    AttendanceService.create_attendance(
                        validated_data={
                            "employee": self.employee,
                            "attendance_date": date(2026, 3, 15),
                            "status": "PRESENT",
                        }
                    )

                    raise RuntimeError(
                        "Simulated transaction rollback"
                    )

        self.assertFalse(
            Notification.objects.filter(
                recipient=user,
                title="Attendance Recorded",
            ).exists()
        )

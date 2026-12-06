

from zoneinfo import ZoneInfo
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone
from datetime import UTC, date, datetime, time
from apps.attendance.models import (
    Attendance,
    OrganizationHoliday,
)
from apps.attendance.services.attendance import AttendanceService
from apps.attendance.tests.factories import (
    create_organization,
    create_branch,
    create_department,
    create_designation,
    create_employee,
    create_shift,
    create_attendance_config,
)


class AttendanceSchedulingIntegrationTests(TestCase):

    def setUp(self):
        self.organization = create_organization()
        self.branch = create_branch(self.organization)
        self.department = create_department(self.organization)
        self.designation = create_designation(self.organization)

        self.employee = create_employee(
            self.organization,
            self.branch,
            self.department,
            self.designation,
        )

        self.shift = create_shift(
            self.organization,
            start_time=time(9, 0),
            end_time=time(18, 0),
            grace_period_minutes=15,
        )

        self.config = create_attendance_config(
            organization=self.organization,
            default_shift=self.shift,
            working_days=[
                "MON",
                "TUE",
                "WED",
                "THU",
                "FRI",
            ],
        )

        self.org_timezone = ZoneInfo("Asia/Kolkata")

    def local_datetime(self, attendance_date, hour, minute=0):
        return datetime(
            attendance_date.year,
            attendance_date.month,
            attendance_date.day,
            hour,
            minute,
            tzinfo=self.org_timezone,
        )

    def create_open_attendance(
        self,
        attendance_date,
        check_in,
        scheduled_start,
        scheduled_end,
        shift=None,
    ):
        return Attendance.objects.create(
            employee=self.employee,
            attendance_date=attendance_date,
            shift=shift or self.shift,
            check_in=check_in,
            scheduled_start=scheduled_start,
            scheduled_end=scheduled_end,
            status="PRESENT",
        )

    # --------------------------------------------------
    # CHECK-IN TESTS
    # --------------------------------------------------

    def test_check_in_stores_shift_and_schedule_snapshot(self):
        attendance_date = date(2026, 3, 5)

        check_in_time = self.local_datetime(
            attendance_date,
            9,
            10,
        )

        with patch(
            "apps.attendance.services.attendance.timezone.now",
            return_value=check_in_time,
        ):
            attendance = AttendanceService.check_in(
                employee=self.employee,
                attendance_date=attendance_date,
            )

        self.assertEqual(attendance.shift, self.shift)

        self.assertEqual(
            attendance.scheduled_start,
            self.local_datetime(
                attendance_date,
                9,
            ).astimezone(UTC),
        )

        self.assertEqual(
            attendance.scheduled_end,
            self.local_datetime(
                attendance_date,
                18,
            ).astimezone(UTC),
        )

        self.assertFalse(attendance.is_late)

    def test_check_in_within_grace_period_is_not_late(self):
        attendance_date = date(2026, 3, 5)

        check_in_time = self.local_datetime(
            attendance_date,
            9,
            15,
        )

        with patch(
            "apps.attendance.services.attendance.timezone.now",
            return_value=check_in_time,
        ):
            attendance = AttendanceService.check_in(
                employee=self.employee,
                attendance_date=attendance_date,
            )

        self.assertFalse(attendance.is_late)

    def test_check_in_after_grace_period_is_late(self):
        attendance_date = date(2026, 3, 5)

        check_in_time = self.local_datetime(
            attendance_date,
            9,
            16,
        )

        with patch(
            "apps.attendance.services.attendance.timezone.now",
            return_value=check_in_time,
        ):
            attendance = AttendanceService.check_in(
                employee=self.employee,
                attendance_date=attendance_date,
            )

        self.assertTrue(attendance.is_late)

    def test_check_in_on_weekly_off_is_rejected(self):
        attendance_date = date(2026, 3, 8)  # Sunday

        check_in_time = self.local_datetime(
            attendance_date,
            9,
        )

        with patch(
            "apps.attendance.services.attendance.timezone.now",
            return_value=check_in_time,
        ):
            with self.assertRaisesMessage(
                ValueError,
                "Check-in is not allowed: WEEKLY_OFF.",
            ):
                AttendanceService.check_in(
                    employee=self.employee,
                    attendance_date=attendance_date,
                )

        self.assertFalse(
            Attendance.objects.filter(
                employee=self.employee,
                attendance_date=attendance_date,
            ).exists()
        )

    def test_check_in_on_organization_holiday_is_rejected(self):
        attendance_date = date(2026, 3, 3)

        OrganizationHoliday.objects.create(
            organization=self.organization,
            name="Test Holiday",
            holiday_date=attendance_date,
            is_active=True,
        )

        check_in_time = self.local_datetime(
            attendance_date,
            9,
        )

        with patch(
            "apps.attendance.services.attendance.timezone.now",
            return_value=check_in_time,
        ):
            with self.assertRaisesMessage(
                ValueError,
                "Check-in is not allowed: ORGANIZATION_HOLIDAY.",
            ):
                AttendanceService.check_in(
                    employee=self.employee,
                    attendance_date=attendance_date,
                )

        self.assertFalse(
            Attendance.objects.filter(
                employee=self.employee,
                attendance_date=attendance_date,
            ).exists()
        )

    def test_check_in_without_active_organization_config_is_rejected(self):
        attendance_date = date(2026, 3, 5)

        self.config.delete()

        check_in_time = self.local_datetime(
            attendance_date,
            9,
        )

        with patch(
            "apps.attendance.services.attendance.timezone.now",
            return_value=check_in_time,
        ):
            with self.assertRaises(ValidationError):
                AttendanceService.check_in(
                    employee=self.employee,
                    attendance_date=attendance_date,
                )

    # --------------------------------------------------
    # CHECK-OUT TESTS
    # --------------------------------------------------

    def test_checkout_before_scheduled_end_is_early(self):
        attendance_date = date(2026, 3, 5)

        check_in = self.local_datetime(
            attendance_date,
            9,
        )

        scheduled_start = self.local_datetime(
            attendance_date,
            9,
        ).astimezone(UTC)

        scheduled_end = self.local_datetime(
            attendance_date,
            18,
        ).astimezone(UTC)

        attendance = self.create_open_attendance(
            attendance_date,
            check_in,
            scheduled_start,
            scheduled_end,
        )

        checkout_time = self.local_datetime(
            attendance_date,
            17,
            59,
        )

        with patch(
            "apps.attendance.services.attendance.timezone.now",
            return_value=checkout_time,
        ):
            attendance = AttendanceService.check_out(
                employee=self.employee,
                attendance_date=attendance_date,
            )

        self.assertTrue(attendance.is_early_checkout)

    def test_checkout_exactly_at_scheduled_end_is_not_early(self):
        attendance_date = date(2026, 3, 5)

        check_in = self.local_datetime(
            attendance_date,
            9,
        )

        scheduled_start = self.local_datetime(
            attendance_date,
            9,
        ).astimezone(UTC)

        scheduled_end = self.local_datetime(
            attendance_date,
            18,
        ).astimezone(UTC)

        self.create_open_attendance(
            attendance_date,
            check_in,
            scheduled_start,
            scheduled_end,
        )

        checkout_time = self.local_datetime(
            attendance_date,
            18,
        )

        with patch(
            "apps.attendance.services.attendance.timezone.now",
            return_value=checkout_time,
        ):
            attendance = AttendanceService.check_out(
                employee=self.employee,
                attendance_date=attendance_date,
            )

        self.assertFalse(attendance.is_early_checkout)

    def test_checkout_after_scheduled_end_is_not_early(self):
        attendance_date = date(2026, 3, 5)

        check_in = self.local_datetime(
            attendance_date,
            9,
        )

        scheduled_start = self.local_datetime(
            attendance_date,
            9,
        ).astimezone(UTC)

        scheduled_end = self.local_datetime(
            attendance_date,
            18,
        ).astimezone(UTC)

        self.create_open_attendance(
            attendance_date,
            check_in,
            scheduled_start,
            scheduled_end,
        )

        checkout_time = self.local_datetime(
            attendance_date,
            18,
            30,
        )

        with patch(
            "apps.attendance.services.attendance.timezone.now",
            return_value=checkout_time,
        ):
            attendance = AttendanceService.check_out(
                employee=self.employee,
                attendance_date=attendance_date,
            )

        self.assertFalse(attendance.is_early_checkout)

    def test_checkout_calculates_actual_work_duration(self):
        attendance_date = date(2026, 3, 5)

        check_in = self.local_datetime(
            attendance_date,
            9,
        )

        scheduled_start = self.local_datetime(
            attendance_date,
            9,
        ).astimezone(UTC)

        scheduled_end = self.local_datetime(
            attendance_date,
            18,
        ).astimezone(UTC)

        self.create_open_attendance(
            attendance_date,
            check_in,
            scheduled_start,
            scheduled_end,
        )

        checkout_time = self.local_datetime(
            attendance_date,
            18,
        )

        with patch(
            "apps.attendance.services.attendance.timezone.now",
            return_value=checkout_time,
        ):
            attendance = AttendanceService.check_out(
                employee=self.employee,
                attendance_date=attendance_date,
            )

        self.assertEqual(
            attendance.work_duration.total_seconds(),
            9 * 60 * 60,
        )

    # --------------------------------------------------
    # OVERNIGHT SHIFT TEST
    # --------------------------------------------------

    def test_overnight_checkout_updates_previous_attendance_date(self):
        attendance_date = date(2026, 3, 6)
        checkout_date = date(2026, 3, 7)

        night_shift = create_shift(
            self.organization,
            code="NIGHT",
            name="Night Shift",
            start_time=time(22, 0),
            end_time=time(6, 0),
        )

        self.config.default_shift = night_shift
        self.config.save(
            update_fields=["default_shift", "updated_at"]
        )

        check_in = self.local_datetime(
            attendance_date,
            22,
        )

        scheduled_start = self.local_datetime(
            attendance_date,
            22,
        ).astimezone(UTC)

        scheduled_end = self.local_datetime(
            checkout_date,
            6,
        ).astimezone(UTC)

        attendance = self.create_open_attendance(
            attendance_date,
            check_in,
            scheduled_start,
            scheduled_end,
            shift=night_shift,
        )

        checkout_time = self.local_datetime(
            checkout_date,
            6,
        )

        with patch(
            "apps.attendance.services.attendance.timezone.now",
            return_value=checkout_time,
        ):
            attendance = AttendanceService.check_out(
                employee=self.employee,
            )

        attendance.refresh_from_db()

        self.assertEqual(
            attendance.attendance_date,
            attendance_date,
        )

        self.assertIsNotNone(attendance.check_out)

        self.assertEqual(
            attendance.check_out,
            scheduled_end,
        )

        self.assertFalse(attendance.is_early_checkout)

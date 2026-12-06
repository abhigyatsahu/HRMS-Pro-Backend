
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.attendance.models import OrganizationHoliday
from apps.attendance.services.attendance_schedule import (
    AttendanceScheduleService,
)

from apps.attendance.tests.factories import (
    create_organization,
    create_branch,
    create_department,
    create_designation,
    create_employee,
    create_shift,
    create_attendance_config,
)


class AttendanceScheduleServiceTests(TestCase):

    def setUp(self):
        self.organization = create_organization()
        self.branch = create_branch(self.organization)
        self.department = create_department(self.organization)
        self.designation = create_designation(self.organization)

        self.employee = create_employee(
            organization=self.organization,
            branch=self.branch,
            department=self.department,
            designation=self.designation,
        )

        self.general_shift = create_shift(
            organization=self.organization,
            code="GENERAL",
            name="General Shift",
            start_time=time(9, 0),
            end_time=time(18, 0),
            grace_period_minutes=15,
        )

        create_attendance_config(
            organization=self.organization,
            default_shift=self.general_shift,
            working_days=["MON", "TUE", "WED", "THU", "FRI"],
        )

        # 7 December 2026 is Monday.
        self.attendance_date = date(2026, 12, 7)

    def test_working_day_returns_true(self):
        result = AttendanceScheduleService.is_working_day(
            organization=self.organization,
            attendance_date=self.attendance_date,
        )

        self.assertTrue(result)

    def test_weekly_off_returns_non_working_schedule(self):
        saturday = date(2026, 12, 12)

        schedule = AttendanceScheduleService.get_schedule(
            employee=self.employee,
            attendance_date=saturday,
        )

        self.assertFalse(schedule["is_working_day"])
        self.assertEqual(schedule["reason"], "WEEKLY_OFF")
        self.assertIsNone(schedule["shift"])

    def test_organization_holiday_returns_non_working_schedule(self):
        OrganizationHoliday.objects.create(
            organization=self.organization,
            name="Test Holiday",
            holiday_date=self.attendance_date,
        )

        schedule = AttendanceScheduleService.get_schedule(
            employee=self.employee,
            attendance_date=self.attendance_date,
        )

        self.assertFalse(schedule["is_working_day"])
        self.assertEqual(
            schedule["reason"],
            "ORGANIZATION_HOLIDAY",
        )

    def test_general_shift_schedule_is_calculated(self):
        schedule = AttendanceScheduleService.get_schedule(
            employee=self.employee,
            attendance_date=self.attendance_date,
        )

        self.assertTrue(schedule["is_working_day"])
        self.assertEqual(schedule["shift"], self.general_shift)
        self.assertEqual(schedule["shift_source"], "ORGANIZATION")

        self.assertEqual(
            schedule["scheduled_start_local"],
            datetime(
                2026, 12, 7, 9, 0,
                tzinfo=ZoneInfo("Asia/Kolkata"),
            ),
        )

        self.assertEqual(
            schedule["scheduled_end_local"],
            datetime(
                2026, 12, 7, 18, 0,
                tzinfo=ZoneInfo("Asia/Kolkata"),
            ),
        )

    def test_overnight_shift_schedule_is_calculated(self):
        night_shift = create_shift(
            organization=self.organization,
            code="NIGHT",
            name="Night Shift",
            start_time=time(22, 0),
            end_time=time(6, 0),
        )

        self.employee_shift_config = (
            self.general_shift
        )

        from apps.attendance.models import OrganizationAttendanceConfig

        config = OrganizationAttendanceConfig.objects.get(
            organization=self.organization,
        )

        config.default_shift = night_shift
        config.save(update_fields=["default_shift"])

        schedule = AttendanceScheduleService.get_schedule(
            employee=self.employee,
            attendance_date=self.attendance_date,
        )

        self.assertEqual(
            schedule["scheduled_start_local"],
            datetime(
                2026, 12, 7, 22, 0,
                tzinfo=ZoneInfo("Asia/Kolkata"),
            ),
        )

        self.assertEqual(
            schedule["scheduled_end_local"],
            datetime(
                2026, 12, 8, 6, 0,
                tzinfo=ZoneInfo("Asia/Kolkata"),
            ),
        )

    def test_employee_joining_date_is_validated(self):
        with self.assertRaises(ValidationError):
            AttendanceScheduleService.get_schedule(
                employee=self.employee,
                attendance_date=date(2025, 12, 31),
            )

    def test_inactive_employee_is_rejected(self):
        self.employee.is_active = False
        self.employee.save(update_fields=["is_active"])

        with self.assertRaises(ValidationError):
            AttendanceScheduleService.get_schedule(
                employee=self.employee,
                attendance_date=self.attendance_date,
            )

    def test_non_active_employment_status_is_rejected(self):
        self.employee.employment_status = "INACTIVE"
        self.employee.save(update_fields=["employment_status"])

        with self.assertRaises(ValidationError):
            AttendanceScheduleService.get_schedule(
                employee=self.employee,
                attendance_date=self.attendance_date,
            )

    def test_deleted_employee_is_rejected(self):
        self.employee.delete()

        with self.assertRaises(ValidationError):
            AttendanceScheduleService.get_schedule(
                employee=self.employee,
                attendance_date=self.attendance_date,
            )

    def test_check_in_within_grace_period_is_not_late(self):
        schedule = AttendanceScheduleService.get_schedule(
            employee=self.employee,
            attendance_date=self.attendance_date,
        )

        actual_check_in = datetime(
            2026, 12, 7, 9, 15,
            tzinfo=ZoneInfo("Asia/Kolkata"),
        )

        result = AttendanceScheduleService.is_late_check_in(
            actual_check_in=actual_check_in,
            schedule=schedule,
        )

        self.assertFalse(result)

    def test_check_in_after_grace_period_is_late(self):
        schedule = AttendanceScheduleService.get_schedule(
            employee=self.employee,
            attendance_date=self.attendance_date,
        )

        actual_check_in = datetime(
            2026, 12, 7, 9, 16,
            tzinfo=ZoneInfo("Asia/Kolkata"),
        )

        result = AttendanceScheduleService.is_late_check_in(
            actual_check_in=actual_check_in,
            schedule=schedule,
        )

        self.assertTrue(result)

    def test_naive_check_in_datetime_is_rejected(self):
        schedule = AttendanceScheduleService.get_schedule(
            employee=self.employee,
            attendance_date=self.attendance_date,
        )

        actual_check_in = datetime(2026, 12, 7, 9, 16)

        with self.assertRaises(ValidationError):
            AttendanceScheduleService.is_late_check_in(
                actual_check_in=actual_check_in,
                schedule=schedule,
            )

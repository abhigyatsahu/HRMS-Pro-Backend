
from datetime import datetime, timedelta, timezone as datetime_timezone
from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.attendance.models import (
    OrganizationAttendanceConfig,
    OrganizationHoliday,
)
from apps.attendance.services.shift_resolution import (
    ShiftResolutionService,
)


class AttendanceScheduleService:
    """
    Calculates an employee's expected attendance schedule.

    This service does not create or modify attendance records.
    """

    WEEKDAY_MAP = {
        0: "MON",
        1: "TUE",
        2: "WED",
        3: "THU",
        4: "FRI",
        5: "SAT",
        6: "SUN",
    }

    @staticmethod
    def _get_config(*, organization):
        config = (
            OrganizationAttendanceConfig.objects
            .filter(
                organization=organization,
                is_active=True,
            )
            .first()
        )

        if not config:
            raise ValidationError(
                "Active attendance configuration was not found "
                "for this organization."
            )

        return config

    @staticmethod
    def _validate_employee(*, employee, attendance_date):
        if employee.is_deleted or not employee.is_active:
            raise ValidationError(
                "Cannot schedule attendance for an inactive "
                "or deleted employee."
            )

        if employee.employment_status != "ACTIVE":
            raise ValidationError(
                "Employee employment status is not ACTIVE."
            )

        if attendance_date < employee.joining_date:
            raise ValidationError(
                "Attendance date cannot be before employee joining date."
            )

    @staticmethod
    def is_holiday(*, organization, attendance_date):
        return OrganizationHoliday.objects.filter(
            organization=organization,
            holiday_date=attendance_date,
            is_active=True,
        ).exists()

    @staticmethod
    def is_working_day(*, organization, attendance_date):
        config = AttendanceScheduleService._get_config(
            organization=organization,
        )

        weekday = AttendanceScheduleService.WEEKDAY_MAP[
            attendance_date.weekday()
        ]

        return weekday in config.working_days

    @staticmethod
    def get_schedule(*, employee, attendance_date):
        """
        Resolve the employee's schedule for a given attendance date.

        Returns a schedule dictionary for working days.
        Returns a non-working result for weekly offs and holidays.
        """

        AttendanceScheduleService._validate_employee(
            employee=employee,
            attendance_date=attendance_date,
        )

        config = AttendanceScheduleService._get_config(
            organization=employee.organization,
        )

        # Check weekly off first.
        weekday = AttendanceScheduleService.WEEKDAY_MAP[
            attendance_date.weekday()
        ]

        if weekday not in config.working_days:
            return {
                "is_working_day": False,
                "reason": "WEEKLY_OFF",
                "attendance_date": attendance_date,
                "shift": None,
                "shift_source": None,
            }

        # Check organization holiday.
        if AttendanceScheduleService.is_holiday(
            organization=employee.organization,
            attendance_date=attendance_date,
        ):
            return {
                "is_working_day": False,
                "reason": "ORGANIZATION_HOLIDAY",
                "attendance_date": attendance_date,
                "shift": None,
                "shift_source": None,
            }

        # Resolve the applicable shift.
        resolution = ShiftResolutionService.resolve_shift_details(
            employee=employee,
            attendance_date=attendance_date,
        )

        shift = resolution["shift"]

        organization_timezone = ZoneInfo(config.timezone)

        # Construct local shift start.
        scheduled_start_local = datetime.combine(
            attendance_date,
            shift.start_time,
            tzinfo=organization_timezone,
        )

        # Construct local shift end.
        scheduled_end_date = attendance_date

        if shift.end_time <= shift.start_time:
            scheduled_end_date += timedelta(days=1)

        scheduled_end_local = datetime.combine(
            scheduled_end_date,
            shift.end_time,
            tzinfo=organization_timezone,
        )

        # Convert to UTC for database storage.
        scheduled_start_utc = scheduled_start_local.astimezone(
            datetime_timezone.utc
        )

        scheduled_end_utc = scheduled_end_local.astimezone(
            datetime_timezone.utc
        )

        late_threshold_local = (
            scheduled_start_local
            + timedelta(minutes=shift.grace_period_minutes)
        )

        late_threshold_utc = late_threshold_local.astimezone(
            datetime_timezone.utc
        )

        return {
            "is_working_day": True,
            "reason": None,
            "attendance_date": attendance_date,
            "shift": shift,
            "shift_source": resolution["source"],
            "assignment": resolution["assignment"],
            "timezone": config.timezone,
            "scheduled_start_local": scheduled_start_local,
            "scheduled_end_local": scheduled_end_local,
            "scheduled_start": scheduled_start_utc,
            "scheduled_end": scheduled_end_utc,
            "late_threshold": late_threshold_utc,
            "grace_period_minutes": shift.grace_period_minutes,
        }

    @staticmethod
    def is_late_check_in(*, actual_check_in, schedule):
        """
        Returns True when actual check-in is later than
        the scheduled start plus the grace period.
        """

        if not schedule.get("is_working_day"):
            raise ValidationError(
                "Cannot calculate lateness for a non-working day."
            )

        if not actual_check_in:
            raise ValidationError(
                "Actual check-in datetime is required."
            )

        if not timezone.is_aware(actual_check_in):
            raise ValidationError(
                "Actual check-in datetime must be timezone-aware."
            )

        actual_check_in_utc = actual_check_in.astimezone(
            datetime_timezone.utc
        )

        return actual_check_in_utc > schedule["late_threshold"]

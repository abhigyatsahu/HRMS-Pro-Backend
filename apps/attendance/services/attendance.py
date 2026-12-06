
import logging
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from apps.attendance.models import (
    Attendance,
    OrganizationAttendanceConfig,
)
from apps.attendance.services.attendance_schedule import (
    AttendanceScheduleService,
)
from apps.notifications.models import Notification
from apps.notifications.services import NotificationService


logger = logging.getLogger(__name__)
User = get_user_model()


class AttendanceService:

    @staticmethod
    def _get_organization_timezone(employee):
        config = OrganizationAttendanceConfig.objects.filter(
            organization=employee.organization,
            is_active=True,
        ).first()

        if config:
            return ZoneInfo(config.timezone)

        return timezone.get_current_timezone()

    @staticmethod
    def _get_organization_today(employee):
        org_timezone = AttendanceService._get_organization_timezone(
            employee
        )
        return timezone.localdate(timezone=org_timezone)

    @staticmethod
    @transaction.atomic
    def create_attendance(*, validated_data):
        attendance = Attendance.objects.create(
            **validated_data
        )

        AttendanceService._calculate_work_duration(
            attendance
        )

        AttendanceService._schedule_attendance_notification(
            recipient_id=attendance.employee.user_id,
            title="Attendance Recorded",
            message=(
                f"Your attendance for {attendance.attendance_date} "
                f"has been recorded with status {attendance.status}."
            ),
        )

        return attendance

    @staticmethod
    @transaction.atomic
    def update_attendance(*, attendance, validated_data):
        for field, value in validated_data.items():
            setattr(attendance, field, value)

        attendance.save()

        AttendanceService._calculate_work_duration(
            attendance
        )

        AttendanceService._schedule_attendance_notification(
            recipient_id=attendance.employee.user_id,
            title="Attendance Updated",
            message=(
                f"Your attendance for {attendance.attendance_date} "
                f"has been updated. Current status: {attendance.status}."
            ),
        )

        return attendance

    @staticmethod
    @transaction.atomic
    def delete_attendance(*, attendance):
        attendance.delete()
        return attendance

    @staticmethod
    @transaction.atomic
    def restore_attendance(*, attendance):
        attendance.restore()
        return attendance

    @staticmethod
    @transaction.atomic
    def check_in(*, employee, attendance_date=None):
        now = timezone.now()

        if attendance_date is None:
            attendance_date = (
                AttendanceService._get_organization_today(employee)
            )

        # Resolve the employee's effective schedule.
        schedule = AttendanceScheduleService.get_schedule(
            employee=employee,
            attendance_date=attendance_date,
        )

        if not schedule["is_working_day"]:
            raise ValueError(
                f"Check-in is not allowed: {schedule['reason']}."
            )

        is_late = AttendanceScheduleService.is_late_check_in(
            actual_check_in=now,
            schedule=schedule,
        )

        attendance, created = Attendance.objects.get_or_create(
            employee=employee,
            attendance_date=attendance_date,
            defaults={
                "status": "PRESENT",
                "check_in": now,
                "shift": schedule["shift"],
                "scheduled_start": schedule["scheduled_start"],
                "scheduled_end": schedule["scheduled_end"],
                "is_late": is_late,
            },
        )

        if not created:
            if attendance.check_in:
                raise ValueError(
                    "Employee has already checked in for this date."
                )

            attendance.check_in = now
            attendance.status = "PRESENT"
            attendance.shift = schedule["shift"]
            attendance.scheduled_start = schedule["scheduled_start"]
            attendance.scheduled_end = schedule["scheduled_end"]
            attendance.is_late = is_late

            attendance.save(
                update_fields=[
                    "check_in",
                    "status",
                    "shift",
                    "scheduled_start",
                    "scheduled_end",
                    "is_late",
                    "updated_at",
                ]
            )

        AttendanceService._schedule_attendance_notification(
            recipient_id=employee.user_id,
            title="Attendance Check-in Successful",
            message=(
                f"Your check-in for {attendance.attendance_date} "
                f"has been recorded successfully."
            ),
        )

        return attendance

    @staticmethod
    def _find_open_attendance(
        *,
        employee,
        attendance_date=None,
        org_timezone=None,
    ):
        queryset = Attendance.objects.select_for_update().filter(
            employee=employee,
            check_in__isnull=False,
            check_out__isnull=True,
        )

        # Explicit attendance date always takes precedence.
        if attendance_date is not None:
            return queryset.filter(
                attendance_date=attendance_date
            ).first()

        today = AttendanceService._get_organization_today(
            employee
        )

        # First, look for an open attendance record from today.
        attendance = queryset.filter(
            attendance_date=today
        ).first()

        if attendance:
            return attendance

        # Otherwise, look for an overnight shift that started
        # on an earlier attendance date but ends today.
        if org_timezone is None:
            org_timezone = (
                AttendanceService._get_organization_timezone(employee)
            )

        previous_records = queryset.filter(
            attendance_date__lt=today,
            scheduled_end__isnull=False,
        ).order_by("-attendance_date")

        for record in previous_records:
            scheduled_end_local = timezone.localtime(
                record.scheduled_end,
                org_timezone,
            )

            if scheduled_end_local.date() == today:
                return record

        return None

    @staticmethod
    @transaction.atomic
    def check_out(*, employee, attendance_date=None):
        org_timezone = (
            AttendanceService._get_organization_timezone(employee)
        )

        attendance = AttendanceService._find_open_attendance(
            employee=employee,
            attendance_date=attendance_date,
            org_timezone=org_timezone,
        )

        if not attendance:
            today = (
                attendance_date
                if attendance_date is not None
                else AttendanceService._get_organization_today(employee)
            )

            existing_attendance = Attendance.objects.filter(
                employee=employee,
                attendance_date=today,
            ).first()

            if existing_attendance:
                if not existing_attendance.check_in:
                    raise ValueError(
                        "Employee must check in before checking out."
                    )

                if existing_attendance.check_out:
                    raise ValueError(
                        "Employee has already checked out for this date."
                    )

            raise ValueError(
                "Attendance record does not exist for this date."
            )

        if attendance.check_out:
            raise ValueError(
                "Employee has already checked out for this date."
            )

        now = timezone.now()

        duration = now - attendance.check_in

        if duration.total_seconds() < 0:
            raise ValueError(
                "Check-out time cannot be earlier than check-in time."
            )

        attendance.check_out = now
        attendance.work_duration = duration

        # Early checkout is calculated against the stored schedule.
        # No early-checkout grace period is applied.
        if attendance.scheduled_end:
            attendance.is_early_checkout = (
                now < attendance.scheduled_end
            )

        attendance.save(
            update_fields=[
                "check_out",
                "work_duration",
                "is_early_checkout",
                "updated_at",
            ]
        )

        AttendanceService._schedule_attendance_notification(
            recipient_id=employee.user_id,
            title="Attendance Check-out Successful",
            message=(
                f"Your check-out for {attendance.attendance_date} "
                f"has been recorded successfully."
            ),
        )

        return attendance

    @staticmethod
    def _calculate_work_duration(attendance):
        if not attendance.check_in or not attendance.check_out:
            return attendance

        duration = (
            attendance.check_out - attendance.check_in
        )

        if duration.total_seconds() < 0:
            raise ValueError(
                "Check-out time cannot be earlier than check-in time."
            )

        attendance.work_duration = duration

        attendance.save(
            update_fields=[
                "work_duration",
                "updated_at",
            ]
        )

        return attendance

    @staticmethod
    def _schedule_attendance_notification(
        *,
        recipient_id,
        title,
        message,
    ):
        if not recipient_id:
            return

        def create_notification():
            try:
                recipient = User.objects.filter(
                    pk=recipient_id,
                    is_active=True,
                ).first()

                if not recipient:
                    return

                NotificationService.create_notification(
                    recipient=recipient,
                    title=title,
                    message=message,
                    notification_type=(
                        Notification.NotificationType.ATTENDANCE
                    ),
                    source=Notification.Source.AUTOMATIC,
                    in_app_enabled=True,
                    email_enabled=True,
                )

            except Exception:
                logger.exception(
                    "Failed to create automatic attendance notification. "
                    "Recipient ID: %s",
                    recipient_id,
                )

        transaction.on_commit(create_notification)

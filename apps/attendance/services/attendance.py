from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.attendance.models import Attendance


class AttendanceService:

    @staticmethod
    @transaction.atomic
    def create_attendance(*, validated_data):
        attendance = Attendance.objects.create(
            **validated_data
        )

        AttendanceService._calculate_work_duration(
            attendance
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
        if attendance_date is None:
            attendance_date = timezone.localdate()

        attendance, created = Attendance.objects.get_or_create(
            employee=employee,
            attendance_date=attendance_date,
            defaults={
                "status": "PRESENT",
                "check_in": timezone.now(),
            },
        )

        if not created:
            if attendance.check_in:
                raise ValueError(
                    "Employee has already checked in for this date."
                )

            attendance.check_in = timezone.now()
            attendance.status = "PRESENT"
            attendance.save(
                update_fields=[
                    "check_in",
                    "status",
                    "updated_at",
                ]
            )

        return attendance

    @staticmethod
    @transaction.atomic
    def check_out(*, employee, attendance_date=None):
        if attendance_date is None:
            attendance_date = timezone.localdate()

        try:
            attendance = Attendance.objects.get(
                employee=employee,
                attendance_date=attendance_date,
            )
        except Attendance.DoesNotExist:
            raise ValueError(
                "Attendance record does not exist for this date."
            )

        if not attendance.check_in:
            raise ValueError(
                "Employee must check in before checking out."
            )

        if attendance.check_out:
            raise ValueError(
                "Employee has already checked out for this date."
            )

        attendance.check_out = timezone.now()

        duration = (
                attendance.check_out -
                attendance.check_in
        )

        attendance.work_duration = duration

        attendance.save(
            update_fields=[
                "check_out",
                "work_duration",
                "updated_at",
            ]
        )

        return attendance

    @staticmethod
    def _calculate_work_duration(attendance):
        if not attendance.check_in or not attendance.check_out:
            return attendance

        duration = (
            attendance.check_out -
            attendance.check_in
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
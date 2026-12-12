from zoneinfo import ZoneInfo

from django.utils import timezone
from rest_framework import serializers

from apps.employees.models import Employee
from apps.attendance.models import (
    Attendance,
    OrganizationAttendanceConfig,
    Shift,
)


def _employee_today(employee):
    config = OrganizationAttendanceConfig.objects.filter(
        organization=employee.organization,
        is_active=True,
    ).first()
    if config:
        return timezone.localdate(timezone=ZoneInfo(config.timezone))
    return timezone.localdate()

class EmployeeNestedSerializer(serializers.ModelSerializer):
    full_name = serializers.ReadOnlyField()

    class Meta:
        model = Employee
        fields = [
            "uuid",
            "employee_code",
            "full_name",
            "work_email",
        ]

class ShiftNestedSerializer(serializers.ModelSerializer):

    class Meta:
        model = Shift
        fields = [
            "uuid",
            "name",
            "code",
            "start_time",
            "end_time",
        ]

class AttendanceSerializer(serializers.ModelSerializer):
    employee = EmployeeNestedSerializer(read_only=True)
    shift = ShiftNestedSerializer(read_only=True)
    class Meta:
        model = Attendance
        fields = [
            "uuid",
            "employee",
            "attendance_date",
            "shift",
            "scheduled_start",
            "scheduled_end",
            "check_in",
            "check_out",
            "status",
            "work_duration",
            "is_late",
            "is_early_checkout",
            "remarks",
            "is_deleted",
            "deleted_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "uuid",
            "employee",
            "work_duration",
            "shift",
            "scheduled_start",
            "scheduled_end",
            "is_deleted",
            "deleted_at",
            "created_at",
            "updated_at",
        ]


class AttendanceCreateSerializer(serializers.ModelSerializer):
    employee = serializers.UUIDField()

    class Meta:
        model = Attendance
        fields = [
            "employee",
            "attendance_date",
            "check_in",
            "check_out",
            "status",
            "is_late",
            "is_early_checkout",
            "remarks",
        ]

    def validate_employee(self, value):
        try:
            return Employee.objects.get(uuid=value)
        except Employee.DoesNotExist:
            raise serializers.ValidationError(
                "Employee does not exist."
            )

    def validate_attendance_date(self, value):
        return value

    def validate(self, attrs):
        employee = attrs["employee"]
        attendance_date = attrs["attendance_date"]

        if attendance_date > _employee_today(employee):
            raise serializers.ValidationError(
                {"attendance_date": "Attendance date cannot be in the future."}
            )

        if Attendance.objects.filter(
            employee=employee,
            attendance_date=attendance_date,
        ).exists():
            raise serializers.ValidationError(
                {
                    "attendance_date": (
                        "Attendance already exists for this employee "
                        "on this date."
                    )
                }
            )

        check_in = attrs.get("check_in")
        check_out = attrs.get("check_out")

        if check_in and check_out and check_out < check_in:
            raise serializers.ValidationError(
                {
                    "check_out": (
                        "Check-out time cannot be earlier than "
                        "check-in time."
                    )
                }
            )

        return attrs


class AttendanceUpdateSerializer(serializers.ModelSerializer):
    employee = serializers.UUIDField(required=False)

    class Meta:
        model = Attendance
        fields = [
            "employee",
            "attendance_date",
            "check_in",
            "check_out",
            "status",
            "is_late",
            "is_early_checkout",
            "remarks",
        ]

    def validate_employee(self, value):
        try:
            return Employee.objects.get(uuid=value)
        except Employee.DoesNotExist:
            raise serializers.ValidationError(
                "Employee does not exist."
            )

    def validate_attendance_date(self, value):
        return value

    def validate(self, attrs):
        instance = self.instance

        employee = attrs.get(
            "employee",
            instance.employee,
        )

        if employee.organization_id != instance.employee.organization_id:
            raise serializers.ValidationError(
                {"employee": "Cannot reassign attendance to another organization."}
            )

        attendance_date = attrs.get(
            "attendance_date",
            instance.attendance_date,
        )

        if attendance_date > _employee_today(employee):
            raise serializers.ValidationError(
                {"attendance_date": "Attendance date cannot be in the future."}
            )

        duplicate_query = Attendance.objects.filter(
            employee=employee,
            attendance_date=attendance_date,
        ).exclude(
            pk=instance.pk,
        )

        if duplicate_query.exists():
            raise serializers.ValidationError(
                {
                    "attendance_date": (
                        "Attendance already exists for this employee "
                        "on this date."
                    )
                }
            )

        check_in = attrs.get(
            "check_in",
            instance.check_in,
        )

        check_out = attrs.get(
            "check_out",
            instance.check_out,
        )

        if check_in and check_out and check_out < check_in:
            raise serializers.ValidationError(
                {
                    "check_out": (
                        "Check-out time cannot be earlier than "
                        "check-in time."
                    )
                }
            )

        return attrs
from rest_framework import serializers

from apps.attendance.models import Attendance
from apps.common.choices.attendance import AttendanceStatusChoices


class AttendanceReportSerializer(serializers.ModelSerializer):
    employee_uuid = serializers.UUIDField(source="employee.uuid", read_only=True)
    employee_code = serializers.CharField(
        source="employee.employee_code", read_only=True
    )
    employee_name = serializers.CharField(
        source="employee.full_name", read_only=True
    )
    organization_name = serializers.CharField(
        source="employee.organization.name", read_only=True, allow_null=True
    )
    department_name = serializers.CharField(
        source="employee.department.name", read_only=True, allow_null=True
    )
    designation_name = serializers.CharField(
        source="employee.designation.name", read_only=True, allow_null=True
    )
    branch_name = serializers.CharField(
        source="employee.branch.name", read_only=True, allow_null=True
    )
    shift_uuid = serializers.UUIDField(
        source="shift.uuid", read_only=True, allow_null=True
    )
    shift_name = serializers.CharField(
        source="shift.name", read_only=True, allow_null=True
    )
    work_hours = serializers.SerializerMethodField()

    class Meta:
        model = Attendance
        fields = [
            "uuid",
            "employee_uuid",
            "employee_code",
            "employee_name",
            "organization_name",
            "branch_name",
            "department_name",
            "designation_name",
            "attendance_date",
            "shift_uuid",
            "shift_name",
            "scheduled_start",
            "scheduled_end",
            "check_in",
            "check_out",
            "status",
            "work_duration",
            "work_hours",
            "is_late",
            "is_early_checkout",
            "remarks",
        ]

    def get_work_hours(self, obj):
        if not obj.work_duration:
            return 0.0
        return round(obj.work_duration.total_seconds() / 3600, 2)


class AttendanceReportFilterSerializer(serializers.Serializer):
    start_date = serializers.DateField(required=False)
    end_date = serializers.DateField(required=False)
    date = serializers.DateField(required=False)
    employee = serializers.UUIDField(required=False)
    department = serializers.UUIDField(required=False)
    designation = serializers.UUIDField(required=False)
    branch = serializers.UUIDField(required=False)
    shift = serializers.UUIDField(required=False)
    status = serializers.ChoiceField(
        choices=AttendanceStatusChoices.choices,
        required=False,
    )
    missing_type = serializers.ChoiceField(
        choices=[("any", "Any"), ("check_in", "Check In"), ("check_out", "Check Out")],
        required=False,
    )
    search = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        start_date = attrs.get("start_date")
        end_date = attrs.get("end_date")
        if start_date and end_date and end_date < start_date:
            raise serializers.ValidationError({
                "end_date": (
                    "End date must be greater than or equal to start date."
                )
            })
        return attrs


class AttendanceMonthlyFilterSerializer(AttendanceReportFilterSerializer):
    month = serializers.IntegerField(min_value=1, max_value=12)
    year = serializers.IntegerField(min_value=2000, max_value=2100)

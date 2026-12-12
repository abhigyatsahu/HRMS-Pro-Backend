from rest_framework import serializers

from apps.common.choices.leave import LeaveStatusChoices, LeaveTypeChoices
from apps.leaves.models import Leave


class LeaveReportSerializer(serializers.ModelSerializer):
    employee_uuid = serializers.UUIDField(source="employee.uuid", read_only=True)
    employee_code = serializers.CharField(
        source="employee.employee_code", read_only=True
    )
    employee_name = serializers.CharField(
        source="employee.full_name", read_only=True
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
    reviewed_by_email = serializers.EmailField(
        source="reviewed_by.email", read_only=True, allow_null=True
    )

    class Meta:
        model = Leave
        fields = [
            "uuid",
            "employee_uuid",
            "employee_code",
            "employee_name",
            "branch_name",
            "department_name",
            "designation_name",
            "leave_type",
            "start_date",
            "end_date",
            "total_days",
            "reason",
            "status",
            "applied_at",
            "reviewed_at",
            "reviewed_by_email",
            "reviewer_remarks",
        ]


class LeaveReportFilterSerializer(serializers.Serializer):
    start_date = serializers.DateField(required=False)
    end_date = serializers.DateField(required=False)
    year = serializers.IntegerField(min_value=2000, max_value=2100, required=False)
    month = serializers.IntegerField(min_value=1, max_value=12, required=False)
    employee = serializers.UUIDField(required=False)
    department = serializers.UUIDField(required=False)
    designation = serializers.UUIDField(required=False)
    branch = serializers.UUIDField(required=False)
    leave_type = serializers.ChoiceField(
        choices=LeaveTypeChoices.choices,
        required=False,
    )
    status = serializers.ChoiceField(
        choices=LeaveStatusChoices.choices,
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

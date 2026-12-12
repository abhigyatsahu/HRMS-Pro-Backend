from zoneinfo import ZoneInfo

from django.utils import timezone
from rest_framework import serializers

from apps.attendance.models import OrganizationAttendanceConfig
from apps.common.choices.leave import (
    LeaveStatusChoices,
    LeaveTypeChoices,
)
from apps.employees.models import Employee
from apps.leaves.models import Leave


def _get_leave_local_date(employee):
    if employee and employee.organization_id:
        config = OrganizationAttendanceConfig.objects.filter(
            organization_id=employee.organization_id,
            is_active=True,
        ).first()
        if config:
            return timezone.localdate(timezone=ZoneInfo(config.timezone))
    return timezone.localdate()


class LeaveEmployeeSerializer(serializers.ModelSerializer):
    full_name = serializers.SerializerMethodField()

    class Meta:
        model = Employee
        fields = [
            "uuid",
            "employee_code",
            "first_name",
            "middle_name",
            "last_name",
            "full_name",
        ]
        read_only_fields = fields

    def get_full_name(self, obj) -> str:
        return " ".join(
            part for part in [
                obj.first_name,
                obj.middle_name,
                obj.last_name,
            ]
            if part
        )


class LeaveSerializer(serializers.ModelSerializer):
    employee = LeaveEmployeeSerializer(read_only=True)
    reviewed_by_uuid = serializers.UUIDField(
        source="reviewed_by.uuid",
        read_only=True,
        allow_null=True,
    )
    reviewed_by_email = serializers.EmailField(
        source="reviewed_by.email",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = Leave
        fields = [
            "uuid",
            "employee",
            "leave_type",
            "start_date",
            "end_date",
            "total_days",
            "reason",
            "status",
            "applied_at",
            "reviewed_at",
            "reviewed_by",
            "reviewed_by_uuid",
            "reviewed_by_email",
            "reviewer_remarks",
            "is_deleted",
            "deleted_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class LeaveCreateSerializer(serializers.ModelSerializer):
    employee = serializers.UUIDField()

    class Meta:
        model = Leave
        fields = [
            "employee",
            "leave_type",
            "start_date",
            "end_date",
            "reason",
        ]

    def validate_employee(self, value):
        user = self.context["request"].user
        role = user.role

        try:
            employee = Employee.objects.get(uuid=value)
        except Employee.DoesNotExist:
            raise serializers.ValidationError(
                "Employee does not exist or is inactive."
            )

        if not employee.is_active:
            raise serializers.ValidationError(
                "Cannot apply leave for an inactive employee."
            )

        # --------------------------------------------------
        # SUPER ADMIN
        # --------------------------------------------------
        if role == "SUPER_ADMIN":
            return employee

        # --------------------------------------------------
        # Organization validation
        # --------------------------------------------------
        if not user.organization_id:
            raise serializers.ValidationError(
                "User is not assigned to an organization."
            )

        if employee.organization_id != user.organization_id:
            raise serializers.ValidationError(
                "Cannot apply leave for an employee outside your organization."
            )

        # --------------------------------------------------
        # ADMIN / HR_MANAGER
        # --------------------------------------------------
        if role in ["ADMIN", "HR_MANAGER"]:
            return employee

        # --------------------------------------------------
        # MANAGER - Self + direct reporting employees
        # --------------------------------------------------
        if role == "MANAGER":
            manager_employee = Employee.objects.filter(
                user=user
            ).first()

            if not manager_employee:
                raise serializers.ValidationError(
                    "Manager employee profile is not configured."
                )

            if (
                    employee.id == manager_employee.id
                    or employee.reporting_manager_id == manager_employee.id
            ):
                return employee

            raise serializers.ValidationError(
                "You can only apply leave for yourself or your direct reports."
            )

        # --------------------------------------------------
        # EMPLOYEE - Self only
        # --------------------------------------------------
        if role == "EMPLOYEE":
            own_employee = Employee.objects.filter(
                user=user
            ).first()

            if not own_employee:
                raise serializers.ValidationError(
                    "Employee profile is not configured."
                )

            if employee.id != own_employee.id:
                raise serializers.ValidationError(
                    "You can only apply leave for yourself."
                )

            return employee

        raise serializers.ValidationError(
            "You do not have permission to apply leave."
        )

    def validate(self, attrs):
        start_date = attrs.get("start_date")
        end_date = attrs.get("end_date")

        if start_date and end_date and end_date < start_date:
            raise serializers.ValidationError({
                "end_date": (
                    "End date cannot be earlier than start date."
                )
            })

        today = _get_leave_local_date(attrs.get("employee"))
        if start_date and start_date < today:
            raise serializers.ValidationError({
                "start_date": (
                    "Leave cannot be applied for a past date."
                )
            })

        return attrs


class LeaveUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Leave
        fields = [
            "leave_type",
            "start_date",
            "end_date",
            "reason",
        ]

    def validate(self, attrs):
        if (
            self.instance
            and self.instance.status != LeaveStatusChoices.PENDING
        ):
            raise serializers.ValidationError(
                "Only pending leave requests can be updated."
            )

        start_date = attrs.get(
            "start_date",
            self.instance.start_date if self.instance else None,
        )
        end_date = attrs.get(
            "end_date",
            self.instance.end_date if self.instance else None,
        )

        if start_date and end_date and end_date < start_date:
            raise serializers.ValidationError({
                "end_date": (
                    "End date cannot be earlier than start date."
                )
            })

        today = _get_leave_local_date(
            self.instance.employee if self.instance else None
        )
        if start_date and start_date < today:
            raise serializers.ValidationError({
                "start_date": (
                    "Leave cannot be applied for a past date."
                )
            })

        return attrs


class LeaveReviewSerializer(serializers.Serializer):
    reviewer_remarks = serializers.CharField(
        required=False,
        allow_blank=True,
    )

    def validate_reviewer_remarks(self, value):
        if self.context.get("action") == "reject" and not value.strip():
            raise serializers.ValidationError(
                "Remarks are required when rejecting leave."
            )
        return value
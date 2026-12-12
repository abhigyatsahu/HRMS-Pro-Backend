from rest_framework import serializers

from apps.common.choices.employment import EmploymentTypeChoices
from apps.common.choices.status import StatusChoices
from apps.employees.models import Employee


class EmployeeReportSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(
        source="department.name",
        read_only=True,
        allow_null=True,
    )
    designation_name = serializers.CharField(
        source="designation.name",
        read_only=True,
        allow_null=True,
    )
    branch_name = serializers.CharField(
        source="branch.name",
        read_only=True,
        allow_null=True,
    )
    organization_name = serializers.CharField(
        source="organization.name",
        read_only=True,
        allow_null=True,
    )
    full_name = serializers.CharField(read_only=True)
    reporting_manager_name = serializers.CharField(
        source="reporting_manager.full_name",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = Employee
        fields = [
            "uuid",
            "employee_code",
            "first_name",
            "middle_name",
            "last_name",
            "full_name",
            "organization_name",
            "branch_name",
            "department_name",
            "designation_name",
            "joining_date",
            "confirmation_date",
            "employment_type",
            "employment_status",
            "is_active",
            "reporting_manager_name",
            "created_at",
        ]


class EmployeeReportFilterSerializer(serializers.Serializer):
    department = serializers.UUIDField(required=False)
    branch = serializers.UUIDField(required=False)
    designation = serializers.UUIDField(required=False)

    employment_status = serializers.ChoiceField(
        choices=StatusChoices.choices,
        required=False,
    )
    employment_type = serializers.ChoiceField(
        choices=EmploymentTypeChoices.choices,
        required=False,
    )

    joining_date_from = serializers.DateField(required=False)
    joining_date_to = serializers.DateField(required=False)

    search = serializers.CharField(
        required=False,
        allow_blank=True,
    )

    def validate(self, attrs):
        start_date = attrs.get("joining_date_from")
        end_date = attrs.get("joining_date_to")

        if start_date and end_date and end_date < start_date:
            raise serializers.ValidationError({
                "joining_date_to": (
                    "End date must be greater than or equal to start date."
                )
            })

        return attrs


class NewJoinerReportFilterSerializer(serializers.Serializer):
    start_date = serializers.DateField()
    end_date = serializers.DateField()

    def validate(self, attrs):
        if attrs["end_date"] < attrs["start_date"]:
            raise serializers.ValidationError({
                "end_date": (
                    "End date must be greater than or equal to start date."
                )
            })

        return attrs

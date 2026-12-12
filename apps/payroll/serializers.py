import uuid as uuid_lib

from django.core.exceptions import ObjectDoesNotExist
from rest_framework import serializers

from apps.employees.models import Employee
from apps.organization.models import Organization
from apps.payroll.models import (
    EmployeeSalary,
    PayrollPeriod,
    PayrollRecord,
    Payslip,
    SalaryStructure,
)


class UUIDOrPKRelatedField(serializers.SlugRelatedField):
    """
    Serializes related objects as UUID strings and accepts UUIDs on input
    (with an integer-PK fallback for internal/legacy callers).
    """

    def __init__(self, **kwargs):
        kwargs.setdefault("slug_field", "uuid")
        super().__init__(**kwargs)

    def to_internal_value(self, data):
        queryset = self.get_queryset()
        if isinstance(data, uuid_lib.UUID):
            try:
                return queryset.get(uuid=data)
            except ObjectDoesNotExist:
                self.fail("does_not_exist", slug_name=self.slug_field, value=str(data))

        if isinstance(data, int) and not isinstance(data, bool):
            try:
                return queryset.get(pk=data)
            except ObjectDoesNotExist:
                self.fail("does_not_exist", slug_name="pk", value=str(data))

        if isinstance(data, str):
            stripped = data.strip()
            try:
                parsed_uuid = uuid_lib.UUID(stripped)
                return queryset.get(uuid=parsed_uuid)
            except ValueError:
                if stripped.isdigit():
                    try:
                        return queryset.get(pk=int(stripped))
                    except ObjectDoesNotExist:
                        self.fail("does_not_exist", slug_name="pk", value=stripped)
                self.fail("invalid")
            except ObjectDoesNotExist:
                self.fail("does_not_exist", slug_name=self.slug_field, value=stripped)

        self.fail("invalid")


class SalaryStructureSerializer(serializers.ModelSerializer):
    organization = UUIDOrPKRelatedField(queryset=Organization.objects.all())
    organization_name = serializers.CharField(
        source="organization.name",
        read_only=True,
    )

    class Meta:
        model = SalaryStructure
        fields = [
            "uuid",
            "organization",
            "organization_name",
            "name",
            "currency",
            "basic_salary",
            "hra",
            "other_allowances",
            "other_deductions",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "uuid",
            "organization_name",
            "created_at",
            "updated_at",
        ]
        validators = []

    def validate(self, attrs):
        organization = attrs.get(
            "organization",
            getattr(self.instance, "organization", None),
        )
        name = attrs.get(
            "name",
            getattr(self.instance, "name", None),
        )
        currency = attrs.get(
            "currency",
            getattr(self.instance, "currency", None),
        )

        if organization and name and currency:
            queryset = SalaryStructure.objects.filter(
                organization=organization,
                name__iexact=name,
                currency=currency,
            )

            if self.instance:
                queryset = queryset.exclude(pk=self.instance.pk)

            if queryset.exists():
                raise serializers.ValidationError({
                    "name": (
                        "A salary structure with this name and currency "
                        "already exists in this organization."
                    )
                })

        return attrs


class EmployeeSalarySerializer(serializers.ModelSerializer):
    employee = UUIDOrPKRelatedField(queryset=Employee.objects.all())
    salary_structure = UUIDOrPKRelatedField(
        queryset=SalaryStructure.objects.all()
    )

    employee_code = serializers.CharField(
        source="employee.employee_code",
        read_only=True,
    )

    employee_name = serializers.CharField(
        source="employee.full_name",
        read_only=True,
    )

    salary_structure_name = serializers.CharField(
        source="salary_structure.name",
        read_only=True,
    )

    currency = serializers.CharField(
        source="salary_structure.currency",
        read_only=True,
    )

    basic_salary = serializers.DecimalField(
        source="salary_structure.basic_salary",
        max_digits=14,
        decimal_places=2,
        read_only=True,
    )
    hra = serializers.DecimalField(
        source="salary_structure.hra",
        max_digits=14,
        decimal_places=2,
        read_only=True,
    )
    other_allowances = serializers.DecimalField(
        source="salary_structure.other_allowances",
        max_digits=14,
        decimal_places=2,
        read_only=True,
    )
    other_deductions = serializers.DecimalField(
        source="salary_structure.other_deductions",
        max_digits=14,
        decimal_places=2,
        read_only=True,
    )

    class Meta:
        model = EmployeeSalary
        fields = [
            "uuid",
            "employee",
            "employee_code",
            "employee_name",
            "salary_structure",
            "salary_structure_name",
            "currency",
            "basic_salary",
            "hra",
            "other_allowances",
            "other_deductions",
            "effective_from",
            "effective_to",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "uuid",
            "is_active",
            "created_at",
            "updated_at",
        ]

    def validate(self, attrs):
        employee = attrs.get(
            "employee",
            getattr(self.instance, "employee", None),
        )

        salary_structure = attrs.get(
            "salary_structure",
            getattr(self.instance, "salary_structure", None),
        )

        effective_from = attrs.get(
            "effective_from",
            getattr(self.instance, "effective_from", None),
        )

        effective_to = attrs.get(
            "effective_to",
            getattr(self.instance, "effective_to", None),
        )

        if employee and salary_structure:
            if employee.organization_id != salary_structure.organization_id:
                raise serializers.ValidationError({
                    "salary_structure": (
                        "Employee and salary structure must belong "
                        "to the same organization."
                    )
                })

        if effective_from and effective_to:
            if effective_to < effective_from:
                raise serializers.ValidationError({
                    "effective_to": (
                        "Effective end date cannot be earlier "
                        "than effective start date."
                    )
                })

        return attrs


class PayrollPeriodSerializer(serializers.ModelSerializer):
    organization = UUIDOrPKRelatedField(
        queryset=Organization.objects.all(),
        required=False,
    )

    organization_name = serializers.CharField(
        source="organization.name",
        read_only=True,
    )

    status_display = serializers.CharField(
        source="get_status_display",
        read_only=True,
    )

    processed_by_email = serializers.EmailField(
        source="processed_by.email",
        read_only=True,
        allow_null=True,
    )
    approved_by_email = serializers.EmailField(
        source="approved_by.email",
        read_only=True,
        allow_null=True,
    )

    start_date = serializers.DateField(read_only=True)
    end_date = serializers.DateField(read_only=True)

    class Meta:
        model = PayrollPeriod
        fields = [
            "uuid",
            "organization",
            "organization_name",
            "month",
            "year",
            "start_date",
            "end_date",
            "status",
            "status_display",
            "processed_by",
            "processed_by_email",
            "approved_by",
            "approved_by_email",
            "processed_at",
            "approved_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "uuid",
            "status",
            "processed_by",
            "processed_by_email",
            "approved_by",
            "approved_by_email",
            "processed_at",
            "approved_at",
            "created_at",
            "updated_at",
        ]

    def validate_month(self, value):
        if value < 1 or value > 12:
            raise serializers.ValidationError(
                "Month must be between 1 and 12."
            )
        return value

    def validate_year(self, value):
        if value < 2000 or value > 9999:
            raise serializers.ValidationError(
                "Year must be between 2000 and 9999."
            )
        return value


class PayrollRecordSerializer(serializers.ModelSerializer):
    payroll_period = serializers.UUIDField(
        source="payroll_period.uuid",
        read_only=True,
    )
    employee = serializers.UUIDField(
        source="employee.uuid",
        read_only=True,
    )
    employee_salary = serializers.UUIDField(
        source="employee_salary.uuid",
        read_only=True,
    )
    payslip_uuid = serializers.UUIDField(
        source="payslip.uuid",
        read_only=True,
        allow_null=True,
    )

    employee_code = serializers.CharField(
        source="employee.employee_code",
        read_only=True,
    )

    employee_name = serializers.CharField(
        source="employee.full_name",
        read_only=True,
    )

    period_month = serializers.IntegerField(
        source="payroll_period.month",
        read_only=True,
    )

    period_year = serializers.IntegerField(
        source="payroll_period.year",
        read_only=True,
    )

    class Meta:
        model = PayrollRecord
        fields = [
            "uuid",
            "payroll_period",
            "period_month",
            "period_year",
            "employee",
            "employee_code",
            "employee_name",
            "employee_salary",
            "payslip_uuid",
            "currency",
            "basic_salary",
            "hra",
            "other_allowances",
            "other_deductions",
            "gross_salary",
            "net_salary",
            "payment_status",
            "paid_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class PayslipSerializer(serializers.ModelSerializer):
    payroll_record = serializers.UUIDField(
        source="payroll_record.uuid",
        read_only=True,
    )
    payroll_record_uuid = serializers.UUIDField(
        source="payroll_record.uuid",
        read_only=True,
    )

    employee_code = serializers.CharField(
        source="payroll_record.employee.employee_code",
        read_only=True,
    )

    employee_name = serializers.CharField(
        source="payroll_record.employee.full_name",
        read_only=True,
    )

    period_month = serializers.IntegerField(
        source="payroll_record.payroll_period.month",
        read_only=True,
    )
    period_year = serializers.IntegerField(
        source="payroll_record.payroll_period.year",
        read_only=True,
    )
    currency = serializers.CharField(
        source="payroll_record.currency",
        read_only=True,
    )
    basic_salary = serializers.DecimalField(
        source="payroll_record.basic_salary",
        max_digits=14,
        decimal_places=2,
        read_only=True,
    )
    hra = serializers.DecimalField(
        source="payroll_record.hra",
        max_digits=14,
        decimal_places=2,
        read_only=True,
    )
    other_allowances = serializers.DecimalField(
        source="payroll_record.other_allowances",
        max_digits=14,
        decimal_places=2,
        read_only=True,
    )
    other_deductions = serializers.DecimalField(
        source="payroll_record.other_deductions",
        max_digits=14,
        decimal_places=2,
        read_only=True,
    )
    gross_salary = serializers.DecimalField(
        source="payroll_record.gross_salary",
        max_digits=14,
        decimal_places=2,
        read_only=True,
    )
    net_salary = serializers.DecimalField(
        source="payroll_record.net_salary",
        max_digits=14,
        decimal_places=2,
        read_only=True,
    )
    payment_status = serializers.CharField(
        source="payroll_record.payment_status",
        read_only=True,
    )

    class Meta:
        model = Payslip
        fields = [
            "uuid",
            "payroll_record",
            "payroll_record_uuid",
            "payslip_number",
            "document",
            "generated_at",
            "created_at",
            "employee_code",
            "employee_name",
            "period_month",
            "period_year",
            "currency",
            "basic_salary",
            "hra",
            "other_allowances",
            "other_deductions",
            "gross_salary",
            "net_salary",
            "payment_status",
        ]
        read_only_fields = fields

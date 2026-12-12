from rest_framework import serializers

from apps.payroll.models import PayrollPeriod, PayrollRecord, Payslip


class PayrollRecordReportSerializer(serializers.ModelSerializer):
    period_uuid = serializers.UUIDField(
        source="payroll_period.uuid", read_only=True
    )
    month = serializers.IntegerField(source="payroll_period.month", read_only=True)
    year = serializers.IntegerField(source="payroll_period.year", read_only=True)
    period_status = serializers.CharField(
        source="payroll_period.status", read_only=True
    )
    organization_name = serializers.CharField(
        source="payroll_period.organization.name", read_only=True, allow_null=True
    )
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
    salary_structure_name = serializers.CharField(
        source="employee_salary.salary_structure.name",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = PayrollRecord
        fields = [
            "uuid",
            "period_uuid",
            "month",
            "year",
            "period_status",
            "organization_name",
            "employee_uuid",
            "employee_code",
            "employee_name",
            "department_name",
            "designation_name",
            "salary_structure_name",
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
        ]


class PayrollPeriodReportSerializer(serializers.ModelSerializer):
    organization_name = serializers.CharField(
        source="organization.name", read_only=True, allow_null=True
    )
    status_display = serializers.CharField(
        source="get_status_display", read_only=True
    )
    record_count = serializers.IntegerField(read_only=True)
    paid_count = serializers.IntegerField(read_only=True)
    pending_count = serializers.IntegerField(read_only=True)
    total_gross_salary = serializers.DecimalField(
        max_digits=16, decimal_places=2, read_only=True
    )
    total_net_salary = serializers.DecimalField(
        max_digits=16, decimal_places=2, read_only=True
    )

    class Meta:
        model = PayrollPeriod
        fields = [
            "uuid",
            "organization_name",
            "month",
            "year",
            "status",
            "status_display",
            "record_count",
            "paid_count",
            "pending_count",
            "total_gross_salary",
            "total_net_salary",
            "processed_at",
            "approved_at",
        ]


class PayslipReportSerializer(serializers.ModelSerializer):
    employee_uuid = serializers.UUIDField(
        source="payroll_record.employee.uuid", read_only=True
    )
    employee_code = serializers.CharField(
        source="payroll_record.employee.employee_code", read_only=True
    )
    employee_name = serializers.CharField(
        source="payroll_record.employee.full_name", read_only=True
    )
    department_name = serializers.CharField(
        source="payroll_record.employee.department.name",
        read_only=True,
        allow_null=True,
    )
    month = serializers.IntegerField(
        source="payroll_record.payroll_period.month", read_only=True
    )
    year = serializers.IntegerField(
        source="payroll_record.payroll_period.year", read_only=True
    )
    currency = serializers.CharField(
        source="payroll_record.currency", read_only=True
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
        source="payroll_record.payment_status", read_only=True
    )

    class Meta:
        model = Payslip
        fields = [
            "uuid",
            "payslip_number",
            "employee_uuid",
            "employee_code",
            "employee_name",
            "department_name",
            "month",
            "year",
            "currency",
            "gross_salary",
            "net_salary",
            "payment_status",
            "generated_at",
        ]


class PayrollReportFilterSerializer(serializers.Serializer):
    month = serializers.IntegerField(min_value=1, max_value=12, required=False)
    year = serializers.IntegerField(min_value=2000, max_value=2100, required=False)
    period = serializers.UUIDField(required=False)
    employee = serializers.UUIDField(required=False)
    department = serializers.UUIDField(required=False)
    branch = serializers.UUIDField(required=False)
    currency = serializers.CharField(max_length=3, required=False)
    payment_status = serializers.ChoiceField(
        choices=PayrollRecord.PaymentStatus.choices,
        required=False,
    )
    period_status = serializers.ChoiceField(
        choices=PayrollPeriod.Status.choices,
        required=False,
    )
    search = serializers.CharField(required=False, allow_blank=True)

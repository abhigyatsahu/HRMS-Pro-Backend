
import uuid
import calendar

from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models
from django.db.models import Q

from apps.employees.models import Employee
from apps.organization.models import Organization


currency_validator = RegexValidator(
    regex=r"^[A-Z]{3}$",
    message="Currency must be a three-letter uppercase code, e.g. INR or USD.",
)


class SalaryStructure(models.Model):

    uuid = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )

    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="salary_structures",
    )

    name = models.CharField(max_length=150)

    currency = models.CharField(
        max_length=3,
        validators=[currency_validator],
    )

    basic_salary = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    hra = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    other_allowances = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    other_deductions = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "salary_structures"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "name", "currency"],
                name="unique_salary_structure_org_name_currency",
            ),
        ]

    def __str__(self):
        return f"{self.name} ({self.currency})"


class EmployeeSalary(models.Model):

    uuid = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )

    employee = models.ForeignKey(
        Employee,
        on_delete=models.PROTECT,
        related_name="salary_assignments",
    )

    salary_structure = models.ForeignKey(
        SalaryStructure,
        on_delete=models.PROTECT,
        related_name="employee_assignments",
    )

    effective_from = models.DateField()

    effective_to = models.DateField(
        null=True,
        blank=True,
    )

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "employee_salaries"
        ordering = ["-effective_from"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(effective_to__isnull=True)
                    | Q(effective_to__gte=models.F("effective_from"))
                ),
                name="employee_salary_valid_effective_dates",
            ),
            models.UniqueConstraint(
                fields=["employee"],
                condition=Q(is_active=True),
                name="unique_active_employee_salary",
            ),
        ]
        indexes = [
            models.Index(
                fields=["employee", "effective_from"],
                name="emp_salary_effective_idx",
            ),
        ]

    def __str__(self):
        return (
            f"{self.employee.employee_code} - "
            f"{self.salary_structure.name}"
        )


class PayrollPeriod(models.Model):

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        CALCULATED = "CALCULATED", "Calculated"
        PENDING_APPROVAL = "PENDING_APPROVAL", "Pending Approval"
        APPROVED = "APPROVED", "Approved"
        PAID = "PAID", "Paid"
        CANCELLED = "CANCELLED", "Cancelled"

    uuid = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )

    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="payroll_periods",
    )

    month = models.PositiveSmallIntegerField()
    year = models.PositiveSmallIntegerField()

    status = models.CharField(
        max_length=30,
        choices=Status.choices,
        default=Status.DRAFT,
    )

    processed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="processed_payroll_periods",
        null=True,
        blank=True,
    )

    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="approved_payroll_periods",
        null=True,
        blank=True,
    )

    processed_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "payroll_periods"
        ordering = ["-year", "-month"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "month", "year"],
                name="unique_payroll_period_org_month_year",
            ),
            models.CheckConstraint(
                condition=Q(month__gte=1) & Q(month__lte=12),
                name="payroll_period_valid_month",
            ),
            models.CheckConstraint(
                condition=Q(year__gte=2000) & Q(year__lte=9999),
                name="payroll_period_valid_year",
            ),
        ]

    @property
    def start_date(self):
        return self._get_period_dates()[0]

    @property
    def end_date(self):
        return self._get_period_dates()[1]

    def _get_period_dates(self):
        from datetime import date

        last_day = calendar.monthrange(
            self.year,
            self.month,
        )[1]

        return (
            date(self.year, self.month, 1),
            date(self.year, self.month, last_day),
        )

    def __str__(self):
        return f"{self.month:02d}/{self.year}"


class PayrollRecord(models.Model):

    class PaymentStatus(models.TextChoices):
        PENDING = "PENDING", "Pending"
        PAID = "PAID", "Paid"

    uuid = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )

    payroll_period = models.ForeignKey(
        PayrollPeriod,
        on_delete=models.PROTECT,
        related_name="payroll_records",
    )

    employee = models.ForeignKey(
        Employee,
        on_delete=models.PROTECT,
        related_name="payroll_records",
    )

    employee_salary = models.ForeignKey(
        EmployeeSalary,
        on_delete=models.PROTECT,
        related_name="payroll_records",
    )

    # Salary snapshot: these values must not change when
    # the employee's assigned salary structure changes.

    currency = models.CharField(
        max_length=3,
        validators=[currency_validator],
    )

    basic_salary = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    hra = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    other_allowances = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    other_deductions = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    gross_salary = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    net_salary = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    payment_status = models.CharField(
        max_length=20,
        choices=PaymentStatus.choices,
        default=PaymentStatus.PENDING,
    )

    paid_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "payroll_records"
        ordering = ["employee__employee_code"]
        constraints = [
            models.UniqueConstraint(
                fields=["payroll_period", "employee"],
                name="unique_employee_payroll_period",
            ),
            models.CheckConstraint(
                condition=Q(net_salary__lte=models.F("gross_salary")),
                name="payroll_net_not_greater_than_gross",
            ),
        ]
        indexes = [
            models.Index(
                fields=["payroll_period", "payment_status"],
                name="payroll_period_payment_idx",
            ),
            models.Index(
                fields=["employee", "created_at"],
                name="payroll_employee_date_idx",
            ),
        ]

    def __str__(self):
        return (
            f"{self.employee.employee_code} - "
            f"{self.payroll_period}"
        )


class Payslip(models.Model):

    uuid = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )

    payroll_record = models.OneToOneField(
        PayrollRecord,
        on_delete=models.PROTECT,
        related_name="payslip",
    )

    payslip_number = models.CharField(
        max_length=50,
        unique=True,
    )

    document = models.FileField(
        upload_to="payroll/payslips/",
        null=True,
        blank=True,
    )

    generated_at = models.DateTimeField(auto_now_add=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "payslips"
        ordering = ["-generated_at"]

    def __str__(self):
        return self.payslip_number


from django.contrib import admin

from apps.payroll.models import (
    SalaryStructure,
    EmployeeSalary,
    PayrollPeriod,
    PayrollRecord,
    Payslip,
)


@admin.register(SalaryStructure)
class SalaryStructureAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "organization",
        "currency",
        "basic_salary",
        "is_active",
        "created_at",
    )
    list_filter = ("currency", "is_active", "organization")
    search_fields = ("name", "organization__name")
    readonly_fields = ("uuid", "created_at", "updated_at")


@admin.register(EmployeeSalary)
class EmployeeSalaryAdmin(admin.ModelAdmin):
    list_display = (
        "employee",
        "salary_structure",
        "effective_from",
        "effective_to",
        "is_active",
    )
    list_filter = ("is_active", "salary_structure__currency")
    search_fields = (
        "employee__employee_code",
        "employee__first_name",
        "employee__last_name",
    )
    readonly_fields = ("uuid", "created_at", "updated_at")


@admin.register(PayrollPeriod)
class PayrollPeriodAdmin(admin.ModelAdmin):
    list_display = (
        "organization",
        "month",
        "year",
        "status",
        "processed_by",
        "approved_by",
    )
    list_filter = ("status", "year", "month", "organization")
    search_fields = ("organization__name",)
    readonly_fields = (
        "uuid",
        "processed_at",
        "approved_at",
        "created_at",
        "updated_at",
    )


@admin.register(PayrollRecord)
class PayrollRecordAdmin(admin.ModelAdmin):
    list_display = (
        "employee",
        "payroll_period",
        "currency",
        "gross_salary",
        "net_salary",
        "payment_status",
    )
    list_filter = (
        "payment_status",
        "currency",
        "payroll_period__year",
        "payroll_period__month",
    )
    search_fields = (
        "employee__employee_code",
        "employee__first_name",
        "employee__last_name",
    )
    readonly_fields = (
        "uuid",
        "created_at",
        "updated_at",
    )


@admin.register(Payslip)
class PayslipAdmin(admin.ModelAdmin):
    list_display = (
        "payslip_number",
        "payroll_record",
        "generated_at",
    )
    search_fields = (
        "payslip_number",
        "payroll_record__employee__employee_code",
    )
    readonly_fields = (
        "uuid",
        "generated_at",
        "created_at",
    )

import logging
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from apps.employees.models import Employee
from apps.payroll.models import (
    EmployeeSalary,
    PayrollPeriod,
    PayrollRecord,
    Payslip,
    SalaryStructure,
)


logger = logging.getLogger(__name__)
TWO_PLACES = Decimal("0.01")
ZERO_DECIMAL = Decimal("0.00")


def quantize_currency(value: Decimal) -> Decimal:
    return Decimal(value).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


class PayrollService:

    @staticmethod
    @transaction.atomic
    def create_salary_structure(*, validated_data):
        return SalaryStructure.objects.create(**validated_data)

    @staticmethod
    @transaction.atomic
    def assign_salary(
        *,
        employee,
        salary_structure,
        effective_from,
    ):
        employee = Employee.objects.select_for_update().get(pk=employee.pk)

        if not employee.is_active or employee.is_deleted:
            raise ValidationError(
                "Salary cannot be assigned to an inactive or deleted employee."
            )

        if employee.organization_id != salary_structure.organization_id:
            raise ValidationError(
                "Employee and salary structure must belong "
                "to the same organization."
            )

        if not salary_structure.is_active:
            raise ValidationError(
                "Cannot assign an inactive salary structure."
            )

        if EmployeeSalary.objects.filter(
            employee=employee,
            is_active=True,
        ).exists():
            raise ValidationError(
                "Employee already has an active salary assignment. "
                "Use revise_salary() to revise the salary."
            )

        return EmployeeSalary.objects.create(
            employee=employee,
            salary_structure=salary_structure,
            effective_from=effective_from,
            is_active=True,
        )

    @staticmethod
    @transaction.atomic
    def revise_salary(
        *,
        employee,
        salary_structure,
        effective_from,
    ):
        employee = Employee.objects.select_for_update().get(pk=employee.pk)

        if not employee.is_active or employee.is_deleted:
            raise ValidationError(
                "Salary cannot be revised for an inactive or deleted employee."
            )

        if employee.organization_id != salary_structure.organization_id:
            raise ValidationError(
                "Employee and salary structure must belong "
                "to the same organization."
            )

        if not salary_structure.is_active:
            raise ValidationError(
                "Cannot assign an inactive salary structure."
            )

        previous_assignment = (
            EmployeeSalary.objects.select_for_update()
            .filter(
                employee=employee,
                is_active=True,
            )
            .first()
        )

        if not previous_assignment:
            raise ValidationError(
                "Employee does not have an active salary assignment."
            )

        if effective_from <= previous_assignment.effective_from:
            raise ValidationError(
                "New salary effective date must be later than "
                "the previous salary effective date."
            )

        previous_assignment.effective_to = effective_from - timedelta(days=1)
        previous_assignment.is_active = False
        previous_assignment.save(
            update_fields=[
                "effective_to",
                "is_active",
                "updated_at",
            ]
        )

        return EmployeeSalary.objects.create(
            employee=employee,
            salary_structure=salary_structure,
            effective_from=effective_from,
            is_active=True,
        )

    @staticmethod
    @transaction.atomic
    def create_payroll_period(
        *,
        organization,
        month,
        year,
    ):
        if not 1 <= month <= 12:
            raise ValidationError(
                "Payroll month must be between 1 and 12."
            )

        if not 2000 <= year <= 9999:
            raise ValidationError("Payroll year is invalid.")

        return PayrollPeriod.objects.create(
            organization=organization,
            month=month,
            year=year,
        )

    @staticmethod
    def _build_records_for_period(period):
        start_date = period.start_date
        end_date = period.end_date
        total_month_days = (end_date - start_date).days + 1

        assignments = (
            EmployeeSalary.objects.select_for_update()
            .select_related(
                "employee",
                "salary_structure",
            )
            .filter(
                employee__organization=period.organization,
                employee__is_active=True,
                employee__is_deleted=False,
                salary_structure__is_active=True,
                effective_from__lte=end_date,
            )
            .filter(
                Q(effective_to__isnull=True)
                | Q(effective_to__gte=start_date)
            )
            .order_by("employee__employee_code", "effective_from")
        )

        by_employee = defaultdict(list)
        for assignment in assignments:
            by_employee[assignment.employee_id].append(assignment)

        records = []
        for emp_assignments in by_employee.values():
            latest_assignment = emp_assignments[-1]
            employee = latest_assignment.employee

            if (
                len(emp_assignments) == 1
                and latest_assignment.effective_from <= start_date
                and (
                    latest_assignment.effective_to is None
                    or latest_assignment.effective_to >= end_date
                )
            ):
                structure = latest_assignment.salary_structure
                basic = quantize_currency(structure.basic_salary)
                hra = quantize_currency(structure.hra)
                allowances = quantize_currency(structure.other_allowances)
                deductions = quantize_currency(structure.other_deductions)
            else:
                basic = ZERO_DECIMAL
                hra = ZERO_DECIMAL
                allowances = ZERO_DECIMAL
                deductions = ZERO_DECIMAL

                for seg in emp_assignments:
                    seg_start = max(start_date, seg.effective_from)
                    seg_end = (
                        min(end_date, seg.effective_to)
                        if seg.effective_to
                        else end_date
                    )
                    if seg_end < seg_start:
                        continue
                    seg_days = (seg_end - seg_start).days + 1
                    ratio = Decimal(seg_days) / Decimal(total_month_days)
                    st = seg.salary_structure
                    basic += quantize_currency(st.basic_salary * ratio)
                    hra += quantize_currency(st.hra * ratio)
                    allowances += quantize_currency(st.other_allowances * ratio)
                    deductions += quantize_currency(st.other_deductions * ratio)

            gross_salary = quantize_currency(basic + hra + allowances)
            net_salary = quantize_currency(gross_salary - deductions)

            if net_salary < ZERO_DECIMAL:
                raise ValidationError(
                    f"Total deductions exceed gross salary for "
                    f"employee {employee.employee_code}."
                )

            records.append(
                PayrollRecord(
                    payroll_period=period,
                    employee=employee,
                    employee_salary=latest_assignment,
                    currency=latest_assignment.salary_structure.currency,
                    basic_salary=basic,
                    hra=hra,
                    other_allowances=allowances,
                    other_deductions=deductions,
                    gross_salary=gross_salary,
                    net_salary=net_salary,
                )
            )

        return records

    @staticmethod
    @transaction.atomic
    def calculate_payroll(
        *,
        payroll_period,
        processed_by,
    ):
        period = PayrollPeriod.objects.select_for_update().get(
            pk=payroll_period.pk
        )

        if period.status != PayrollPeriod.Status.DRAFT:
            raise ValidationError(
                "Only draft payroll periods can be calculated."
            )

        records = PayrollService._build_records_for_period(period)

        if not records:
            raise ValidationError(
                "No eligible employees with salary assignments "
                "covering the payroll month were found."
            )

        PayrollRecord.objects.bulk_create(records)

        period.status = PayrollPeriod.Status.PENDING_APPROVAL
        period.processed_by = processed_by
        period.processed_at = timezone.now()

        period.save(
            update_fields=[
                "status",
                "processed_by",
                "processed_at",
                "updated_at",
            ]
        )

        return PayrollRecord.objects.filter(
            payroll_period=period
        ).select_related(
            "employee",
            "employee_salary",
            "payroll_period",
        )

    @staticmethod
    @transaction.atomic
    def recalculate_payroll(*, payroll_period, processed_by):
        period = PayrollPeriod.objects.select_for_update().get(
            pk=payroll_period.pk
        )

        if period.status not in (
            PayrollPeriod.Status.DRAFT,
            PayrollPeriod.Status.CALCULATED,
            PayrollPeriod.Status.PENDING_APPROVAL,
        ):
            raise ValidationError(
                "Finalized or cancelled payroll periods cannot be recalculated."
            )

        if period.payroll_records.filter(
            Q(payment_status=PayrollRecord.PaymentStatus.PAID)
            | Q(payslip__isnull=False)
        ).exists():
            raise ValidationError(
                "Cannot recalculate payroll with paid records or generated payslips."
            )

        period.payroll_records.all().delete()

        records = PayrollService._build_records_for_period(period)
        if not records:
            raise ValidationError(
                "No eligible employees with salary assignments "
                "covering the payroll month were found."
            )

        PayrollRecord.objects.bulk_create(records)

        period.status = PayrollPeriod.Status.PENDING_APPROVAL
        period.processed_by = processed_by
        period.processed_at = timezone.now()
        period.save(
            update_fields=[
                "status",
                "processed_by",
                "processed_at",
                "updated_at",
            ]
        )

        return PayrollRecord.objects.filter(
            payroll_period=period
        ).select_related(
            "employee",
            "employee_salary",
            "payroll_period",
        )

    @staticmethod
    @transaction.atomic
    def cancel_payroll(*, payroll_period):
        period = PayrollPeriod.objects.select_for_update().get(
            pk=payroll_period.pk
        )

        if period.status in (
            PayrollPeriod.Status.APPROVED,
            PayrollPeriod.Status.PAID,
            PayrollPeriod.Status.CANCELLED,
        ):
            raise ValidationError(
                "Approved, paid, or already cancelled payroll periods cannot be cancelled."
            )

        if period.payroll_records.filter(
            Q(payment_status=PayrollRecord.PaymentStatus.PAID)
            | Q(payslip__isnull=False)
        ).exists():
            raise ValidationError(
                "Cannot cancel payroll with paid records or generated payslips."
            )

        period.payroll_records.all().delete()
        period.status = PayrollPeriod.Status.CANCELLED
        period.save(update_fields=["status", "updated_at"])
        return period

    @staticmethod
    @transaction.atomic
    def approve_payroll(
        *,
        payroll_period,
        approved_by,
    ):
        period = PayrollPeriod.objects.select_for_update().get(
            pk=payroll_period.pk
        )

        if period.status != PayrollPeriod.Status.PENDING_APPROVAL:
            raise ValidationError(
                "Only payroll awaiting approval can be approved."
            )

        if not period.payroll_records.exists():
            raise ValidationError("Payroll has no records to approve.")

        period.status = PayrollPeriod.Status.APPROVED
        period.approved_by = approved_by
        period.approved_at = timezone.now()

        period.save(
            update_fields=[
                "status",
                "approved_by",
                "approved_at",
                "updated_at",
            ]
        )

        return period

    @staticmethod
    @transaction.atomic
    def mark_as_paid(*, payroll_period):
        period = PayrollPeriod.objects.select_for_update().get(
            pk=payroll_period.pk
        )

        if period.status != PayrollPeriod.Status.APPROVED:
            raise ValidationError(
                "Only approved payroll can be marked as paid."
            )

        paid_at = timezone.now()

        updated_count = period.payroll_records.filter(
            payment_status=PayrollRecord.PaymentStatus.PENDING,
        ).update(
            payment_status=PayrollRecord.PaymentStatus.PAID,
            paid_at=paid_at,
            updated_at=paid_at,
        )

        if updated_count == 0:
            raise ValidationError("No pending payroll records were found.")

        period.status = PayrollPeriod.Status.PAID

        period.save(
            update_fields=[
                "status",
                "updated_at",
            ]
        )

        return period

    @staticmethod
    @transaction.atomic
    def generate_payslip(*, payroll_record):
        record = (
            PayrollRecord.objects.select_for_update()
            .select_related(
                "payroll_period",
                "employee",
            )
            .get(pk=payroll_record.pk)
        )

        if record.payroll_period.status not in (
            PayrollPeriod.Status.APPROVED,
            PayrollPeriod.Status.PAID,
        ):
            raise ValidationError(
                "Payslips can only be generated after payroll approval."
            )

        existing_payslip = Payslip.objects.filter(
            payroll_record=record
        ).first()

        if existing_payslip:
            return existing_payslip

        payslip_number = (
            f"PS-{record.payroll_period.year}"
            f"{record.payroll_period.month:02d}-"
            f"{record.employee.employee_code}"
        )

        try:
            return Payslip.objects.create(
                payroll_record=record,
                payslip_number=payslip_number,
            )
        except IntegrityError:
            logger.exception(
                "Failed to generate payslip for payroll record %s",
                record.pk,
            )
            raise ValidationError(
                "Unable to generate payslip. Please retry."
            )


def models_effective_to_filter(end_date):
    return Q(effective_to__isnull=True) | Q(effective_to__gte=end_date)

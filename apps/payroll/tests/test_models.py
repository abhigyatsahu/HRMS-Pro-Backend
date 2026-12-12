
from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.attendance.tests.factories import (
    create_branch,
    create_department,
    create_designation,
    create_employee,
    create_organization,
)

from apps.payroll.models import (
    EmployeeSalary,
    PayrollPeriod,
    PayrollRecord,
    Payslip,
    SalaryStructure,
)


class PayrollModelTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.organization = create_organization(
            code="PAY-ORG",
            name="Payroll Test Organization",
        )
        cls.branch = create_branch(cls.organization)
        cls.department = create_department(cls.organization)
        cls.designation = create_designation(cls.organization)

        cls.employee = create_employee(
            cls.organization,
            cls.branch,
            cls.department,
            cls.designation,
            employee_code="PAY001",
        )

        cls.salary_structure = SalaryStructure.objects.create(
            organization=cls.organization,
            name="Standard Salary",
            currency="INR",
            basic_salary=Decimal("30000.00"),
            hra=Decimal("10000.00"),
            other_allowances=Decimal("5000.00"),
            other_deductions=Decimal("2000.00"),
        )

        cls.employee_salary = EmployeeSalary.objects.create(
            employee=cls.employee,
            salary_structure=cls.salary_structure,
            effective_from=date(2026, 1, 1),
        )

        cls.payroll_period = PayrollPeriod.objects.create(
            organization=cls.organization,
            month=3,
            year=2026,
        )

    def create_payroll_record(self, **overrides):
        data = {
            "payroll_period": self.payroll_period,
            "employee": self.employee,
            "employee_salary": self.employee_salary,
            "currency": "INR",
            "basic_salary": Decimal("30000.00"),
            "hra": Decimal("10000.00"),
            "other_allowances": Decimal("5000.00"),
            "other_deductions": Decimal("2000.00"),
            "gross_salary": Decimal("45000.00"),
            "net_salary": Decimal("43000.00"),
        }
        data.update(overrides)

        return PayrollRecord.objects.create(**data)

    def test_create_salary_structure(self):
        self.assertEqual(
            self.salary_structure.currency,
            "INR",
        )
        self.assertEqual(
            self.salary_structure.basic_salary,
            Decimal("30000.00"),
        )

    def test_salary_structure_rejects_invalid_currency(self):
        structure = SalaryStructure(
            organization=self.organization,
            name="Invalid Currency",
            currency="IN",
            basic_salary=Decimal("30000.00"),
        )

        with self.assertRaises(ValidationError):
            structure.full_clean()

    def test_create_employee_salary_assignment(self):
        self.assertEqual(
            self.employee_salary.employee,
            self.employee,
        )
        self.assertEqual(
            self.employee_salary.salary_structure,
            self.salary_structure,
        )

    def test_employee_salary_rejects_invalid_effective_dates(self):
        assignment = EmployeeSalary(
            employee=self.employee,
            salary_structure=self.salary_structure,
            effective_from=date(2026, 5, 1),
            effective_to=date(2026, 4, 30),
        )

        with self.assertRaises(ValidationError):
            assignment.full_clean()

    def test_employee_cannot_have_two_active_salary_assignments(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                EmployeeSalary.objects.create(
                    employee=self.employee,
                    salary_structure=self.salary_structure,
                    effective_from=date(2026, 4, 1),
                    is_active=True,
                )

    def test_create_payroll_period(self):
        self.assertEqual(
            self.payroll_period.start_date,
            date(2026, 3, 1),
        )
        self.assertEqual(
            self.payroll_period.end_date,
            date(2026, 3, 31),
        )

    def test_payroll_period_rejects_invalid_month(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                PayrollPeriod.objects.create(
                    organization=self.organization,
                    month=13,
                    year=2026,
                )

    def test_create_payroll_record(self):
        record = self.create_payroll_record()

        self.assertEqual(
            record.gross_salary,
            Decimal("45000.00"),
        )
        self.assertEqual(
            record.net_salary,
            Decimal("43000.00"),
        )
        self.assertEqual(
            record.payment_status,
            PayrollRecord.PaymentStatus.PENDING,
        )

    def test_payroll_record_rejects_net_greater_than_gross(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.create_payroll_record(
                    gross_salary=Decimal("40000.00"),
                    net_salary=Decimal("43000.00"),
                )

    def test_employee_cannot_have_duplicate_payroll_records_in_period(self):
        self.create_payroll_record()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.create_payroll_record()

    def test_create_payslip(self):
        record = self.create_payroll_record()

        payslip = Payslip.objects.create(
            payroll_record=record,
            payslip_number="PAY-2026-03-0001",
        )

        self.assertEqual(
            payslip.payroll_record,
            record,
        )

    def test_payroll_record_cannot_have_multiple_payslips(self):
        record = self.create_payroll_record()

        Payslip.objects.create(
            payroll_record=record,
            payslip_number="PAY-2026-03-0002",
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Payslip.objects.create(
                    payroll_record=record,
                    payslip_number="PAY-2026-03-0003",
                )

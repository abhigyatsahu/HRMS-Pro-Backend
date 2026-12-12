
from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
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
from apps.payroll.services import PayrollService


User = get_user_model()


class PayrollServiceTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.organization = create_organization(
            code="SRV-ORG",
            name="Payroll Service Organization",
        )

        cls.branch = create_branch(
            cls.organization,
            code="SRV-BR",
        )

        cls.department = create_department(
            cls.organization,
            code="SRV-DEP",
        )

        cls.designation = create_designation(
            cls.organization,
            code="SRV-DES",
        )

        cls.employee = create_employee(
            cls.organization,
            cls.branch,
            cls.department,
            cls.designation,
            employee_code="SRV001",
        )

        cls.user = User.objects.create_user(
            username="payroll_processor",
            email="processor@test.com",
            password="TestPassword123!",
            role="HR_MANAGER",
            organization=cls.organization,
        )

        cls.reviewer = User.objects.create_user(
            username="payroll_reviewer",
            email="reviewer@test.com",
            password="TestPassword123!",
            role="ADMIN",
            organization=cls.organization,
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

    def create_salary_assignment(self, **overrides):
        data = {
            "employee": self.employee,
            "salary_structure": self.salary_structure,
            "effective_from": date(2026, 1, 1),
            "is_active": True,
        }
        data.update(overrides)

        return EmployeeSalary.objects.create(**data)

    def create_period(self, **overrides):
        data = {
            "organization": self.organization,
            "month": 3,
            "year": 2026,
        }
        data.update(overrides)

        return PayrollPeriod.objects.create(**data)

    def test_create_salary_structure(self):
        structure = PayrollService.create_salary_structure(
            validated_data={
                "organization": self.organization,
                "name": "Senior Developer",
                "currency": "USD",
                "basic_salary": Decimal("5000.00"),
                "hra": Decimal("1000.00"),
            }
        )

        self.assertEqual(structure.currency, "USD")
        self.assertEqual(
            structure.basic_salary,
            Decimal("5000.00"),
        )

    def test_assign_salary(self):
        assignment = PayrollService.assign_salary(
            employee=self.employee,
            salary_structure=self.salary_structure,
            effective_from=date(2026, 1, 1),
        )

        self.assertEqual(assignment.employee, self.employee)
        self.assertTrue(assignment.is_active)

    def test_assign_salary_rejects_second_active_assignment(self):
        self.create_salary_assignment()

        with self.assertRaises(ValidationError):
            PayrollService.assign_salary(
                employee=self.employee,
                salary_structure=self.salary_structure,
                effective_from=date(2026, 4, 1),
            )

    def test_assign_salary_rejects_different_organization(self):
        other_org = create_organization(
            code="SRV-OTHER",
            name="Other Payroll Organization",
        )

        other_structure = SalaryStructure.objects.create(
            organization=other_org,
            name="Other Salary",
            currency="INR",
            basic_salary=Decimal("25000.00"),
        )

        with self.assertRaises(ValidationError):
            PayrollService.assign_salary(
                employee=self.employee,
                salary_structure=other_structure,
                effective_from=date(2026, 1, 1),
            )

    def test_revise_salary_closes_previous_assignment(self):
        previous = self.create_salary_assignment()

        revised_structure = SalaryStructure.objects.create(
            organization=self.organization,
            name="Revised Salary",
            currency="INR",
            basic_salary=Decimal("40000.00"),
        )

        revised = PayrollService.revise_salary(
            employee=self.employee,
            salary_structure=revised_structure,
            effective_from=date(2026, 4, 1),
        )

        previous.refresh_from_db()

        self.assertFalse(previous.is_active)
        self.assertEqual(
            previous.effective_to,
            date(2026, 3, 31),
        )

        self.assertTrue(revised.is_active)
        self.assertEqual(
            revised.effective_from,
            date(2026, 4, 1),
        )

    def test_revise_salary_rejects_invalid_effective_date(self):
        self.create_salary_assignment()

        with self.assertRaises(ValidationError):
            PayrollService.revise_salary(
                employee=self.employee,
                salary_structure=self.salary_structure,
                effective_from=date(2025, 12, 1),
            )

    def test_create_payroll_period(self):
        period = PayrollService.create_payroll_period(
            organization=self.organization,
            month=4,
            year=2026,
        )

        self.assertEqual(period.month, 4)
        self.assertEqual(period.year, 2026)
        self.assertEqual(
            period.status,
            PayrollPeriod.Status.DRAFT,
        )

    def test_calculate_payroll(self):
        self.create_salary_assignment()
        period = self.create_period()

        records = list(
            PayrollService.calculate_payroll(
                payroll_period=period,
                processed_by=self.user,
            )
        )

        self.assertEqual(len(records), 1)

        record = records[0]

        self.assertEqual(
            record.gross_salary,
            Decimal("45000.00"),
        )
        self.assertEqual(
            record.net_salary,
            Decimal("43000.00"),
        )
        self.assertEqual(record.currency, "INR")

        period.refresh_from_db()

        self.assertEqual(
            period.status,
            PayrollPeriod.Status.PENDING_APPROVAL,
        )

    def test_calculate_payroll_preserves_salary_snapshot(self):
        self.create_salary_assignment()
        period = self.create_period()

        records = list(
            PayrollService.calculate_payroll(
                payroll_period=period,
                processed_by=self.user,
            )
        )

        record = records[0]

        revised_structure = SalaryStructure.objects.create(
            organization=self.organization,
            name="New Salary",
            currency="INR",
            basic_salary=Decimal("50000.00"),
            hra=Decimal("15000.00"),
        )

        PayrollService.revise_salary(
            employee=self.employee,
            salary_structure=revised_structure,
            effective_from=date(2026, 4, 1),
        )

        record.refresh_from_db()

        self.assertEqual(
            record.basic_salary,
            Decimal("30000.00"),
        )
        self.assertEqual(
            record.gross_salary,
            Decimal("45000.00"),
        )

    def test_calculate_payroll_rejects_no_eligible_employee(self):
        period = self.create_period()

        with self.assertRaises(ValidationError):
            PayrollService.calculate_payroll(
                payroll_period=period,
                processed_by=self.user,
            )

        period.refresh_from_db()

        self.assertEqual(
            period.status,
            PayrollPeriod.Status.DRAFT,
        )

    def test_approve_payroll(self):
        self.create_salary_assignment()
        period = self.create_period()

        PayrollService.calculate_payroll(
            payroll_period=period,
            processed_by=self.user,
        )

        approved = PayrollService.approve_payroll(
            payroll_period=period,
            approved_by=self.reviewer,
        )

        self.assertEqual(
            approved.status,
            PayrollPeriod.Status.APPROVED,
        )
        self.assertEqual(
            approved.approved_by,
            self.reviewer,
        )

    def test_approve_draft_payroll_is_rejected(self):
        period = self.create_period()

        with self.assertRaises(ValidationError):
            PayrollService.approve_payroll(
                payroll_period=period,
                approved_by=self.reviewer,
            )

    def test_mark_payroll_as_paid(self):
        self.create_salary_assignment()
        period = self.create_period()

        PayrollService.calculate_payroll(
            payroll_period=period,
            processed_by=self.user,
        )

        PayrollService.approve_payroll(
            payroll_period=period,
            approved_by=self.reviewer,
        )

        paid_period = PayrollService.mark_as_paid(
            payroll_period=period,
        )

        self.assertEqual(
            paid_period.status,
            PayrollPeriod.Status.PAID,
        )

        record = PayrollRecord.objects.get(
            payroll_period=period,
        )

        self.assertEqual(
            record.payment_status,
            PayrollRecord.PaymentStatus.PAID,
        )
        self.assertIsNotNone(record.paid_at)

    def test_mark_unapproved_payroll_as_paid_is_rejected(self):
        period = self.create_period()

        with self.assertRaises(ValidationError):
            PayrollService.mark_as_paid(
                payroll_period=period,
            )

    def test_generate_payslip_after_approval(self):
        self.create_salary_assignment()
        period = self.create_period()

        records = PayrollService.calculate_payroll(
            payroll_period=period,
            processed_by=self.user,
        )

        record = records.first()

        PayrollService.approve_payroll(
            payroll_period=period,
            approved_by=self.reviewer,
        )

        payslip = PayrollService.generate_payslip(
            payroll_record=record,
        )

        self.assertEqual(
            payslip.payroll_record,
            record,
        )
        self.assertTrue(payslip.payslip_number.startswith("PS-"))

    def test_generate_payslip_before_approval_is_rejected(self):
        self.create_salary_assignment()
        period = self.create_period()

        records = PayrollService.calculate_payroll(
            payroll_period=period,
            processed_by=self.user,
        )

        with self.assertRaises(ValidationError):
            PayrollService.generate_payslip(
                payroll_record=records.first(),
            )

    def test_generate_payslip_returns_existing_payslip(self):
        self.create_salary_assignment()
        period = self.create_period()

        records = PayrollService.calculate_payroll(
            payroll_period=period,
            processed_by=self.user,
        )

        record = records.first()

        PayrollService.approve_payroll(
            payroll_period=period,
            approved_by=self.reviewer,
        )

        first = PayrollService.generate_payslip(
            payroll_record=record,
        )

        second = PayrollService.generate_payslip(
            payroll_record=record,
        )

        self.assertEqual(first.pk, second.pk)
        self.assertEqual(Payslip.objects.count(), 1)

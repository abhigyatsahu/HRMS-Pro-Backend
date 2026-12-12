
from datetime import date
from decimal import Decimal

from django.test import TestCase
from rest_framework.exceptions import ValidationError

from apps.attendance.tests.factories import (
    create_branch,
    create_department,
    create_designation,
    create_employee,
    create_organization,
)

from apps.payroll.models import (
    EmployeeSalary,
    SalaryStructure,
)
from apps.payroll.serializers import (
    EmployeeSalarySerializer,
    PayrollPeriodSerializer,
    SalaryStructureSerializer,
)


class PayrollSerializerTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.organization = create_organization(
            code="SER-ORG",
            name="Serializer Test Organization",
        )
        cls.branch = create_branch(
            cls.organization,
            code="SER-BR",
        )
        cls.department = create_department(
            cls.organization,
            code="SER-DEP",
        )
        cls.designation = create_designation(
            cls.organization,
            code="SER-DES",
        )

        cls.employee = create_employee(
            cls.organization,
            cls.branch,
            cls.department,
            cls.designation,
            employee_code="SER001",
        )

        cls.salary_structure = SalaryStructure.objects.create(
            organization=cls.organization,
            name="Standard Salary",
            currency="INR",
            basic_salary=Decimal("30000.00"),
            hra=Decimal("10000.00"),
        )

    def test_salary_structure_serializer_valid_data(self):
        serializer = SalaryStructureSerializer(
            data={
                "organization": self.organization.pk,
                "name": "Senior Developer",
                "currency": "USD",
                "basic_salary": "5000.00",
                "hra": "1000.00",
                "other_allowances": "200.00",
                "other_deductions": "100.00",
            }
        )

        self.assertTrue(
            serializer.is_valid(),
            serializer.errors,
        )

    def test_salary_structure_rejects_duplicate_name_and_currency(self):
        serializer = SalaryStructureSerializer(
            data={
                "organization": self.organization.pk,
                "name": "Standard Salary",
                "currency": "INR",
                "basic_salary": "35000.00",
            }
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("name", serializer.errors)

    def test_salary_structure_accepts_same_name_in_different_currency(self):
        serializer = SalaryStructureSerializer(
            data={
                "organization": self.organization.pk,
                "name": "Standard Salary",
                "currency": "USD",
                "basic_salary": "3500.00",
            }
        )

        self.assertTrue(
            serializer.is_valid(),
            serializer.errors,
        )

    def test_employee_salary_serializer_valid_data(self):
        serializer = EmployeeSalarySerializer(
            data={
                "employee": self.employee.pk,
                "salary_structure": self.salary_structure.pk,
                "effective_from": "2026-04-01",
            }
        )

        self.assertTrue(
            serializer.is_valid(),
            serializer.errors,
        )

    def test_employee_salary_rejects_different_organization(self):
        other_org = create_organization(
            code="OTHER-ORG",
            name="Other Organization",
        )

        other_structure = SalaryStructure.objects.create(
            organization=other_org,
            name="Other Salary",
            currency="INR",
            basic_salary=Decimal("25000.00"),
        )

        serializer = EmployeeSalarySerializer(
            data={
                "employee": self.employee.pk,
                "salary_structure": other_structure.pk,
                "effective_from": "2026-04-01",
            }
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("salary_structure", serializer.errors)

    def test_employee_salary_rejects_invalid_effective_dates(self):
        serializer = EmployeeSalarySerializer(
            data={
                "employee": self.employee.pk,
                "salary_structure": self.salary_structure.pk,
                "effective_from": "2026-05-01",
                "effective_to": "2026-04-30",
            }
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("effective_to", serializer.errors)

    def test_employee_salary_serializer_allows_revision_to_be_handled_by_service(self):
        EmployeeSalary.objects.create(
            employee=self.employee,
            salary_structure=self.salary_structure,
            effective_from=date(2026, 1, 1),
        )

        new_structure = SalaryStructure.objects.create(
            organization=self.organization,
            name="Revised Salary",
            currency="INR",
            basic_salary=Decimal("40000.00"),
        )

        serializer = EmployeeSalarySerializer(
            data={
                "employee": self.employee.pk,
                "salary_structure": new_structure.pk,
                "effective_from": "2026-04-01",
            }
        )

        self.assertTrue(
            serializer.is_valid(),
            serializer.errors,
        )

    def test_payroll_period_rejects_invalid_month(self):
        serializer = PayrollPeriodSerializer(
            data={
                "organization": self.organization.pk,
                "month": 13,
                "year": 2026,
            }
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("month", serializer.errors)

    def test_payroll_period_rejects_invalid_year(self):
        serializer = PayrollPeriodSerializer(
            data={
                "organization": self.organization.pk,
                "month": 4,
                "year": 1999,
            }
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("year", serializer.errors)

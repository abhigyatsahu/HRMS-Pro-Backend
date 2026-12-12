from datetime import date

from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.attendance.tests.factories import (
    create_branch,
    create_department,
    create_designation,
    create_employee,
    create_organization,
)
from apps.payroll.models import (
    PayrollPeriod,
    PayrollRecord,
    SalaryStructure,
)
from apps.payroll.services import PayrollService


User = get_user_model()


class PayrollAPITests(APITestCase):

    @classmethod
    def setUpTestData(cls):
        cls.organization = create_organization(
            code="PAY-ORG-1",
            name="Payroll Organization 1",
        )

        cls.other_organization = create_organization(
            code="PAY-ORG-2",
            name="Payroll Organization 2",
        )

        cls.branch = create_branch(
            cls.organization,
            code="PAY-BR-1",
        )
        cls.department = create_department(
            cls.organization,
            code="PAY-DEP-1",
        )
        cls.designation = create_designation(
            cls.organization,
            code="PAY-DES-1",
        )

        cls.employee = create_employee(
            cls.organization,
            cls.branch,
            cls.department,
            cls.designation,
            employee_code="PAY001",
        )

        cls.other_employee = create_employee(
            cls.other_organization,
            create_branch(
                cls.other_organization,
                code="PAY-BR-2",
            ),
            create_department(
                cls.other_organization,
                code="PAY-DEP-2",
            ),
            create_designation(
                cls.other_organization,
                code="PAY-DES-2",
            ),
            employee_code="PAY002",
        )

        cls.admin = User.objects.create_user(
            username="payroll_admin",
            email="payrolladmin@test.com",
            password="TestPassword123!",
            role="ADMIN",
            organization=cls.organization,
        )

        cls.hr_manager = User.objects.create_user(
            username="payroll_hr",
            email="payrollhr@test.com",
            password="TestPassword123!",
            role="HR_MANAGER",
            organization=cls.organization,
        )

        cls.employee_user = User.objects.create_user(
            username="payroll_employee",
            email="payrollemployee@test.com",
            password="TestPassword123!",
            role="EMPLOYEE",
            organization=cls.organization,
        )

        cls.manager = User.objects.create_user(
            username="payroll_manager",
            email="payrollmanager@test.com",
            password="TestPassword123!",
            role="MANAGER",
            organization=cls.organization,
        )

        cls.employee.user = cls.employee_user
        cls.employee.save(update_fields=["user"])

        cls.manager_employee = create_employee(
            cls.organization,
            cls.branch,
            cls.department,
            cls.designation,
            employee_code="PAY003",
            reporting_manager=None,
        )

        cls.manager_employee.user = cls.manager
        cls.manager_employee.save(update_fields=["user"])

        cls.employee.reporting_manager = cls.manager_employee
        cls.employee.save(update_fields=["reporting_manager"])

        # Create a salary structure and assignment for the test employee.
        cls.salary_structure = SalaryStructure.objects.create(
            organization=cls.organization,
            name="Standard Salary",
            currency="INR",
            basic_salary="30000.00",
            hra="10000.00",
            other_allowances="5000.00",
            other_deductions="2000.00",
        )

        PayrollService.assign_salary(
            employee=cls.employee,
            salary_structure=cls.salary_structure,
            effective_from=date(2026, 1, 1),
        )

        cls.payroll_period = PayrollService.create_payroll_period(
            organization=cls.organization,
            month=1,
            year=2026,
        )

        PayrollService.calculate_payroll(
            payroll_period=cls.payroll_period,
            processed_by=cls.hr_manager,
        )

        PayrollService.approve_payroll(
            payroll_period=cls.payroll_period,
            approved_by=cls.admin,
        )

        cls.payroll_record = PayrollRecord.objects.get(
            payroll_period=cls.payroll_period,
            employee=cls.employee,
        )

        cls.payslip = PayrollService.generate_payslip(
            payroll_record=cls.payroll_record,
        )

    def test_unauthenticated_user_cannot_access_salary_structures(self):
        response = self.client.get(
            reverse("salary-structure-list-create")
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_hr_manager_can_list_salary_structures(self):
        self.client.force_authenticate(user=self.hr_manager)

        response = self.client.get(
            reverse("salary-structure-list-create")
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

    def test_employee_cannot_access_salary_structures(self):
        self.client.force_authenticate(user=self.employee_user)

        response = self.client.get(
            reverse("salary-structure-list-create")
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_hr_manager_cannot_access_another_organization_structure(self):
        other_structure = SalaryStructure.objects.create(
            organization=self.other_organization,
            name="Other Organization Salary",
            currency="INR",
            basic_salary="25000.00",
        )

        self.client.force_authenticate(user=self.hr_manager)

        response = self.client.get(
            reverse(
                "salary-structure-detail",
                kwargs={"uuid": other_structure.uuid},
            )
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_employee_can_only_see_own_payroll_records(self):
        self.client.force_authenticate(user=self.employee_user)

        response = self.client.get(
            reverse("payroll-record-list")
        )
        # print("\nPAYROLL RECORD RESPONSE:", response.data)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        results = response.data["data"]["items"]

        self.assertEqual(len(results), 1)
        self.assertEqual(
            results[0]["employee_code"],
            self.employee.employee_code,
        )

    def test_manager_cannot_approve_payroll(self):
        self.client.force_authenticate(user=self.manager)

        response = self.client.post(
            reverse(
                "payroll-period-approve",
                kwargs={"uuid": self.payroll_period.uuid},
            )
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_hr_manager_can_list_payroll_periods(self):
        self.client.force_authenticate(user=self.hr_manager)

        response = self.client.get(
            reverse("payroll-period-list-create")
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

    def test_employee_cannot_access_payroll_periods(self):
        self.client.force_authenticate(user=self.employee_user)

        response = self.client.get(
            reverse("payroll-period-list-create")
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_employee_can_only_see_own_payslips(self):
        self.client.force_authenticate(user=self.employee_user)

        response = self.client.get(
            reverse("payroll-payslip-list")
        )
        # print("\nPAYSLIP RESPONSE:", response.data)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        results = response.data["data"]["items"]

        self.assertEqual(len(results), 1)
        self.assertEqual(
            results[0]["employee_code"],
            self.employee.employee_code,
        )

    def test_hr_manager_can_generate_payslip(self):
        self.client.force_authenticate(user=self.hr_manager)

        response = self.client.post(
            reverse(
                "payroll-generate-payslip",
                kwargs={"uuid": self.payroll_record.uuid},
            )
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        self.assertEqual(
            response.data["data"]["payslip_number"],
            self.payslip.payslip_number,
        )
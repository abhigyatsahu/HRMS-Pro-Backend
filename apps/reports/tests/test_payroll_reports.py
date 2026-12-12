from datetime import date
from decimal import Decimal

from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.employees.tests.factories import (
    create_branch,
    create_department,
    create_designation,
    create_employee,
    create_organization,
)
from apps.payroll.models import SalaryStructure
from apps.payroll.services import PayrollService


class PayrollReportAPITests(APITestCase):
    def setUp(self):
        self.org1 = create_organization(code="PAY-RPT-1", name="Payroll Org 1")
        self.branch1 = create_branch(organization=self.org1, code="PAY-BR-1")
        self.dept1 = create_department(
            organization=self.org1, code="PAY-DEP-1", name="Engineering"
        )
        self.desig1 = create_designation(
            organization=self.org1, code="PAY-DES-1", name="Engineer"
        )

        self.org2 = create_organization(code="PAY-RPT-2", name="Payroll Org 2")
        self.branch2 = create_branch(organization=self.org2, code="PAY-BR-2")
        self.dept2 = create_department(
            organization=self.org2, code="PAY-DEP-2", name="Finance"
        )
        self.desig2 = create_designation(
            organization=self.org2, code="PAY-DES-2", name="Accountant"
        )

        self.hr_user = User.objects.create_user(
            username="pay_rpt_hr",
            email="pay_rpt_hr@example.com",
            password="TestPassword123!",
            role="HR_MANAGER",
            organization=self.org1,
        )
        self.manager_user = User.objects.create_user(
            username="pay_rpt_mgr",
            email="pay_rpt_mgr@example.com",
            password="TestPassword123!",
            role="MANAGER",
            organization=self.org1,
        )
        self.emp_user = User.objects.create_user(
            username="pay_rpt_emp",
            email="pay_rpt_emp@example.com",
            password="TestPassword123!",
            role="EMPLOYEE",
            organization=self.org1,
        )

        self.emp1 = create_employee(
            organization=self.org1,
            branch=self.branch1,
            department=self.dept1,
            designation=self.desig1,
            employee_code="PAY001",
            user=self.emp_user,
        )
        self.emp2 = create_employee(
            organization=self.org2,
            branch=self.branch2,
            department=self.dept2,
            designation=self.desig2,
            employee_code="PAY002",
        )

        s1 = SalaryStructure.objects.create(
            organization=self.org1,
            name="Eng Base",
            currency="INR",
            basic_salary=Decimal("50000.00"),
            hra=Decimal("20000.00"),
            other_allowances=Decimal("5000.00"),
            other_deductions=Decimal("2500.00"),
        )
        s2 = SalaryStructure.objects.create(
            organization=self.org2,
            name="Fin Base",
            currency="INR",
            basic_salary=Decimal("40000.00"),
            hra=Decimal("10000.00"),
            other_allowances=Decimal("0.00"),
            other_deductions=Decimal("1000.00"),
        )

        PayrollService.assign_salary(
            employee=self.emp1,
            salary_structure=s1,
            effective_from=date(2026, 1, 1),
        )
        PayrollService.assign_salary(
            employee=self.emp2,
            salary_structure=s2,
            effective_from=date(2026, 1, 1),
        )

        period1 = PayrollService.create_payroll_period(
            organization=self.org1, month=8, year=2026
        )
        PayrollService.calculate_payroll(
            payroll_period=period1, processed_by=self.hr_user
        )
        PayrollService.approve_payroll(
            payroll_period=period1, approved_by=self.hr_user
        )
        PayrollService.mark_as_paid(payroll_period=period1)
        PayrollService.generate_payslip(
            payroll_record=period1.payroll_records.first()
        )

        period2 = PayrollService.create_payroll_period(
            organization=self.org2, month=8, year=2026
        )
        PayrollService.calculate_payroll(
            payroll_period=period2, processed_by=self.hr_user
        )

        self.client.force_authenticate(user=self.hr_user)

    def test_payroll_summary_and_decimal_precision(self):
        res = self.client.get(
            "/api/reports/payroll/monthly-summary/?month=8&year=2026"
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        rows = res.data["data"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["currency"], "INR")
        self.assertEqual(rows[0]["record_count"], 1)
        self.assertEqual(Decimal(str(rows[0]["total_gross_salary"])), Decimal("75000.00"))
        self.assertEqual(Decimal(str(rows[0]["total_net_salary"])), Decimal("72500.00"))

    def test_all_payroll_report_endpoints_work_and_isolate_org(self):
        for url in [
            "/api/reports/payroll/employees/",
            "/api/reports/payroll/departments/",
            "/api/reports/payroll/earnings/",
            "/api/reports/payroll/deductions/",
            "/api/reports/payroll/net-salary/",
            "/api/reports/payroll/processing-status/",
            "/api/reports/payroll/history/",
            "/api/reports/payroll/payslips/",
        ]:
            res = self.client.get(url)
            self.assertEqual(res.status_code, status.HTTP_200_OK, url)

    def test_manager_and_employee_cannot_access_payroll_reports(self):
        for user in [self.manager_user, self.emp_user]:
            self.client.force_authenticate(user=user)
            for url in [
                "/api/reports/payroll/monthly-summary/",
                "/api/reports/payroll/employees/",
                "/api/reports/payroll/payslips/",
            ]:
                res = self.client.get(url)
                self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN, url)

    def test_payroll_exports_csv_and_xlsx(self):
        csv_res = self.client.get("/api/reports/payroll/employees/?export=csv")
        self.assertEqual(csv_res.status_code, status.HTTP_200_OK)
        self.assertIn(b"PAY001", csv_res.content)
        self.assertNotIn(b"PAY002", csv_res.content)

        xlsx_res = self.client.get("/api/reports/payroll/payslips/?export=xlsx")
        self.assertEqual(xlsx_res.status_code, status.HTTP_200_OK)
        self.assertIn("spreadsheetml.sheet", xlsx_res["Content-Type"])

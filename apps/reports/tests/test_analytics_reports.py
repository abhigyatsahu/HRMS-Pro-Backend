from datetime import date
from decimal import Decimal

from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.attendance.models import Attendance
from apps.common.choices.attendance import AttendanceStatusChoices
from apps.common.choices.leave import LeaveStatusChoices, LeaveTypeChoices
from apps.employees.tests.factories import (
    create_branch,
    create_department,
    create_designation,
    create_employee,
    create_organization,
)
from apps.leaves.models import Leave
from apps.payroll.models import SalaryStructure
from apps.payroll.services import PayrollService


class AnalyticsReportAPITests(APITestCase):
    def setUp(self):
        self.org = create_organization(code="ANA-ORG-1", name="Analytics Org")
        self.branch = create_branch(organization=self.org, code="ANA-BR-1")
        self.dept = create_department(
            organization=self.org, code="ANA-DEP-1", name="Engineering"
        )
        self.desig = create_designation(
            organization=self.org, code="ANA-DES-1", name="Engineer"
        )

        self.admin = User.objects.create_user(
            username="ana_admin",
            email="ana_admin@example.com",
            password="TestPassword123!",
            role="ADMIN",
            organization=self.org,
        )
        self.manager_user = User.objects.create_user(
            username="ana_mgr",
            email="ana_mgr@example.com",
            password="TestPassword123!",
            role="MANAGER",
            organization=self.org,
        )
        self.emp_user = User.objects.create_user(
            username="ana_emp",
            email="ana_emp@example.com",
            password="TestPassword123!",
            role="EMPLOYEE",
            organization=self.org,
        )

        self.mgr_emp = create_employee(
            organization=self.org,
            branch=self.branch,
            department=self.dept,
            designation=self.desig,
            employee_code="ANAMGR1",
            joining_date=date(2026, 2, 1),
            user=self.manager_user,
        )
        self.emp1 = create_employee(
            organization=self.org,
            branch=self.branch,
            department=self.dept,
            designation=self.desig,
            employee_code="ANAEMP1",
            joining_date=date(2026, 3, 1),
            reporting_manager=self.mgr_emp,
            user=self.emp_user,
        )

        today = date.today()
        Attendance.objects.create(
            employee=self.emp1,
            attendance_date=today,
            status=AttendanceStatusChoices.PRESENT,
        )
        Leave.objects.create(
            employee=self.emp1,
            leave_type=LeaveTypeChoices.CASUAL,
            start_date=today,
            end_date=today,
            total_days=1,
            status=LeaveStatusChoices.PENDING,
        )

        structure = SalaryStructure.objects.create(
            organization=self.org,
            name="Standard",
            currency="INR",
            basic_salary=Decimal("30000.00"),
        )
        PayrollService.assign_salary(
            employee=self.emp1,
            salary_structure=structure,
            effective_from=date(2026, 1, 1),
        )
        period = PayrollService.create_payroll_period(
            organization=self.org, month=today.month, year=today.year
        )
        PayrollService.calculate_payroll(
            payroll_period=period, processed_by=self.admin
        )

    def test_admin_dashboard_analytics_and_alias(self):
        self.client.force_authenticate(user=self.admin)
        for url in [
            "/api/reports/analytics/dashboard/",
            "/api/dashboard/stats/",
        ]:
            res = self.client.get(url)
            self.assertEqual(res.status_code, status.HTTP_200_OK, url)
            data = res.data["data"]
            self.assertEqual(data["scope"], "organization")
            self.assertEqual(data["employees"]["total_employees"], 2)
            self.assertEqual(data["attendance_today"]["present_count"], 1)
            self.assertEqual(data["leaves"]["pending_requests"], 1)
            self.assertIsNotNone(data["payroll_summary"])

    def test_manager_and_employee_dashboard_hide_payroll(self):
        self.client.force_authenticate(user=self.manager_user)
        mgr_res = self.client.get("/api/dashboard/stats/")
        self.assertEqual(mgr_res.status_code, status.HTTP_200_OK)
        self.assertEqual(mgr_res.data["data"]["scope"], "team")
        self.assertIsNone(mgr_res.data["data"]["payroll_summary"])

        self.client.force_authenticate(user=self.emp_user)
        emp_res = self.client.get("/api/dashboard/stats/")
        self.assertEqual(emp_res.status_code, status.HTTP_200_OK)
        self.assertEqual(emp_res.data["data"]["scope"], "self")
        self.assertIsNone(emp_res.data["data"]["employees"])
        self.assertIsNone(emp_res.data["data"]["payroll_summary"])

    def test_hr_trends_and_new_employee_branch_demographics_endpoints(self):
        self.client.force_authenticate(user=self.admin)
        trends = self.client.get("/api/reports/analytics/trends/?year=2026")
        self.assertEqual(trends.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(len(trends.data["data"]["joining_trends"]), 1)

        branches = self.client.get("/api/reports/employees/branches/")
        self.assertEqual(branches.status_code, status.HTTP_200_OK)
        self.assertEqual(branches.data["data"][0]["employee_count"], 2)

        demo = self.client.get("/api/reports/employees/demographics/")
        self.assertEqual(demo.status_code, status.HTTP_200_OK)
        self.assertIn("by_employment_type", demo.data["data"])

        self.client.force_authenticate(user=self.emp_user)
        self.assertEqual(
            self.client.get("/api/reports/analytics/trends/").status_code,
            status.HTTP_403_FORBIDDEN,
        )

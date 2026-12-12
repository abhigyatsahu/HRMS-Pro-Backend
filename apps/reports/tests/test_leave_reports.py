from datetime import date

from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.common.choices.leave import LeaveStatusChoices, LeaveTypeChoices
from apps.employees.tests.factories import (
    create_branch,
    create_department,
    create_designation,
    create_employee,
    create_organization,
)
from apps.leaves.models import Leave


class LeaveReportAPITests(APITestCase):
    def setUp(self):
        self.org1 = create_organization(code="LV-RPT-1", name="Leave Org 1")
        self.branch1 = create_branch(organization=self.org1, code="LV-BR-1")
        self.dept1 = create_department(
            organization=self.org1, code="LV-DEP-1", name="Engineering"
        )
        self.desig1 = create_designation(
            organization=self.org1, code="LV-DES-1", name="Engineer"
        )

        self.org2 = create_organization(code="LV-RPT-2", name="Leave Org 2")
        self.branch2 = create_branch(organization=self.org2, code="LV-BR-2")
        self.dept2 = create_department(
            organization=self.org2, code="LV-DEP-2", name="Finance"
        )
        self.desig2 = create_designation(
            organization=self.org2, code="LV-DES-2", name="Accountant"
        )

        self.hr_user = User.objects.create_user(
            username="lv_rpt_hr",
            email="lv_rpt_hr@example.com",
            password="TestPassword123!",
            role="HR_MANAGER",
            organization=self.org1,
        )
        self.manager_user = User.objects.create_user(
            username="lv_rpt_mgr",
            email="lv_rpt_mgr@example.com",
            password="TestPassword123!",
            role="MANAGER",
            organization=self.org1,
        )
        self.emp_user = User.objects.create_user(
            username="lv_rpt_emp",
            email="lv_rpt_emp@example.com",
            password="TestPassword123!",
            role="EMPLOYEE",
            organization=self.org1,
        )

        self.manager_emp = create_employee(
            organization=self.org1,
            branch=self.branch1,
            department=self.dept1,
            designation=self.desig1,
            employee_code="LVMGR001",
            user=self.manager_user,
        )
        self.direct_report = create_employee(
            organization=self.org1,
            branch=self.branch1,
            department=self.dept1,
            designation=self.desig1,
            employee_code="LVEMP001",
            reporting_manager=self.manager_emp,
            user=self.emp_user,
        )
        self.other_emp_org1 = create_employee(
            organization=self.org1,
            branch=self.branch1,
            department=self.dept1,
            designation=self.desig1,
            employee_code="LVEMP002",
        )
        self.other_emp_org2 = create_employee(
            organization=self.org2,
            branch=self.branch2,
            department=self.dept2,
            designation=self.desig2,
            employee_code="LVEMP003",
        )

        Leave.objects.create(
            employee=self.direct_report,
            leave_type=LeaveTypeChoices.CASUAL,
            start_date=date(2026, 6, 1),
            end_date=date(2026, 6, 3),
            total_days=3,
            status=LeaveStatusChoices.APPROVED,
        )
        Leave.objects.create(
            employee=self.other_emp_org1,
            leave_type=LeaveTypeChoices.SICK,
            start_date=date(2026, 6, 10),
            end_date=date(2026, 6, 11),
            total_days=2,
            status=LeaveStatusChoices.PENDING,
        )
        Leave.objects.create(
            employee=self.other_emp_org1,
            leave_type=LeaveTypeChoices.EARNED,
            start_date=date(2026, 7, 1),
            end_date=date(2026, 7, 2),
            total_days=2,
            status=LeaveStatusChoices.REJECTED,
        )
        Leave.objects.create(
            employee=self.other_emp_org2,
            leave_type=LeaveTypeChoices.CASUAL,
            start_date=date(2026, 6, 5),
            end_date=date(2026, 6, 6),
            total_days=2,
            status=LeaveStatusChoices.APPROVED,
        )

        self.client.force_authenticate(user=self.hr_user)

    def test_leave_application_status_and_summary_reports(self):
        apps_res = self.client.get("/api/reports/leaves/applications/")
        self.assertEqual(apps_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(apps_res.data["data"]["items"]), 3)

        approved = self.client.get("/api/reports/leaves/approved/")
        self.assertEqual(len(approved.data["data"]["items"]), 1)

        pending = self.client.get("/api/reports/leaves/pending/")
        self.assertEqual(len(pending.data["data"]["items"]), 1)

        rejected = self.client.get("/api/reports/leaves/rejected/")
        self.assertEqual(len(rejected.data["data"]["items"]), 1)

        summary = self.client.get("/api/reports/leaves/summary/?year=2026")
        self.assertEqual(summary.status_code, status.HTTP_200_OK)
        self.assertEqual(summary.data["data"]["summary"]["total_requests"], 3)
        self.assertEqual(summary.data["data"]["summary"]["approved_days"], 3)
        self.assertEqual(len(summary.data["data"]["monthly_breakdown"]), 2)

    def test_leave_employee_department_type_utilization_reports(self):
        for url in [
            "/api/reports/leaves/employees/",
            "/api/reports/leaves/departments/",
            "/api/reports/leaves/types/",
            "/api/reports/leaves/utilization/",
        ]:
            res = self.client.get(url)
            self.assertEqual(res.status_code, status.HTTP_200_OK, url)

    def test_manager_team_isolation_and_employee_forbidden(self):
        self.client.force_authenticate(user=self.manager_user)
        res = self.client.get("/api/reports/leaves/applications/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res.data["data"]["items"]), 1)
        self.assertEqual(
            res.data["data"]["items"][0]["employee_code"], "LVEMP001"
        )

        self.client.force_authenticate(user=self.emp_user)
        res_emp = self.client.get("/api/reports/leaves/applications/")
        self.assertEqual(res_emp.status_code, status.HTTP_403_FORBIDDEN)

    def test_leave_exports_csv_and_xlsx(self):
        csv_res = self.client.get("/api/reports/leaves/applications/?export=csv")
        self.assertEqual(csv_res.status_code, status.HTTP_200_OK)
        self.assertIn(b"LVEMP001", csv_res.content)
        self.assertNotIn(b"LVEMP003", csv_res.content)

        xlsx_res = self.client.get("/api/reports/leaves/utilization/?export=xlsx")
        self.assertEqual(xlsx_res.status_code, status.HTTP_200_OK)
        self.assertIn("spreadsheetml.sheet", xlsx_res["Content-Type"])

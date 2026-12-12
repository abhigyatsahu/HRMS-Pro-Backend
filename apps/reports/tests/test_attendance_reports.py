from datetime import date, datetime, timedelta, timezone as dt_timezone

from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.attendance.models import Attendance, Shift
from apps.common.choices.attendance import AttendanceStatusChoices
from apps.employees.tests.factories import (
    create_branch,
    create_department,
    create_designation,
    create_employee,
    create_organization,
)


class AttendanceReportAPITests(APITestCase):
    def setUp(self):
        self.org1 = create_organization(code="ATT-RPT-1", name="Att Org 1")
        self.branch1 = create_branch(organization=self.org1, code="ATT-BR-1")
        self.dept1 = create_department(
            organization=self.org1, code="ATT-DEP-1", name="Engineering"
        )
        self.desig1 = create_designation(
            organization=self.org1, code="ATT-DES-1", name="Engineer"
        )
        self.shift1 = Shift.objects.create(
            organization=self.org1,
            name="Morning Shift",
            code="MORN",
            start_time="09:00:00",
            end_time="18:00:00",
        )

        self.org2 = create_organization(code="ATT-RPT-2", name="Att Org 2")
        self.branch2 = create_branch(organization=self.org2, code="ATT-BR-2")
        self.dept2 = create_department(
            organization=self.org2, code="ATT-DEP-2", name="Sales"
        )
        self.desig2 = create_designation(
            organization=self.org2, code="ATT-DES-2", name="Executive"
        )

        self.hr_user = User.objects.create_user(
            username="att_rpt_hr",
            email="att_rpt_hr@example.com",
            password="TestPassword123!",
            role="HR_MANAGER",
            organization=self.org1,
        )
        self.manager_user = User.objects.create_user(
            username="att_rpt_mgr",
            email="att_rpt_mgr@example.com",
            password="TestPassword123!",
            role="MANAGER",
            organization=self.org1,
        )
        self.emp_user = User.objects.create_user(
            username="att_rpt_emp",
            email="att_rpt_emp@example.com",
            password="TestPassword123!",
            role="EMPLOYEE",
            organization=self.org1,
        )
        self.super_admin = User.objects.create_user(
            username="att_rpt_sa",
            email="att_rpt_sa@example.com",
            password="TestPassword123!",
            role="SUPER_ADMIN",
            organization=None,
        )

        self.manager_emp = create_employee(
            organization=self.org1,
            branch=self.branch1,
            department=self.dept1,
            designation=self.desig1,
            employee_code="MGR001",
            first_name="Manager",
            user=self.manager_user,
        )
        self.direct_report = create_employee(
            organization=self.org1,
            branch=self.branch1,
            department=self.dept1,
            designation=self.desig1,
            employee_code="EMP001",
            first_name="Direct",
            reporting_manager=self.manager_emp,
            user=self.emp_user,
        )
        self.other_emp_org1 = create_employee(
            organization=self.org1,
            branch=self.branch1,
            department=self.dept1,
            designation=self.desig1,
            employee_code="EMP002",
            first_name="Unrelated",
        )
        self.other_emp_org2 = create_employee(
            organization=self.org2,
            branch=self.branch2,
            department=self.dept2,
            designation=self.desig2,
            employee_code="EMP003",
            first_name="Foreign",
        )

        self.target_date = date(2026, 5, 12)
        t_in = datetime(2026, 5, 12, 9, 20, tzinfo=dt_timezone.utc)
        t_out = datetime(2026, 5, 12, 17, 30, tzinfo=dt_timezone.utc)

        Attendance.objects.create(
            employee=self.direct_report,
            attendance_date=self.target_date,
            shift=self.shift1,
            check_in=t_in,
            check_out=t_out,
            work_duration=timedelta(hours=8, minutes=10),
            status=AttendanceStatusChoices.PRESENT,
            is_late=True,
            is_early_checkout=True,
        )
        Attendance.objects.create(
            employee=self.other_emp_org1,
            attendance_date=self.target_date,
            shift=self.shift1,
            check_in=t_in,
            check_out=None,
            status=AttendanceStatusChoices.PRESENT,
            is_late=False,
        )
        Attendance.objects.create(
            employee=self.other_emp_org2,
            attendance_date=self.target_date,
            status=AttendanceStatusChoices.ABSENT,
        )

        self.client.force_authenticate(user=self.hr_user)

    def test_attendance_summary_and_org_isolation(self):
        response = self.client.get("/api/reports/attendance/summary/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.data["data"]
        self.assertEqual(data["total_records"], 2)
        self.assertEqual(data["present_count"], 2)
        self.assertEqual(data["late_count"], 1)
        self.assertEqual(data["early_checkout_count"], 1)
        self.assertEqual(data["missing_check_out_count"], 1)

    def test_daily_and_monthly_attendance_reports(self):
        daily = self.client.get(
            f"/api/reports/attendance/daily/?date={self.target_date.isoformat()}"
        )
        self.assertEqual(daily.status_code, status.HTTP_200_OK)
        self.assertEqual(len(daily.data["data"]["items"]), 2)

        monthly = self.client.get(
            "/api/reports/attendance/monthly/?month=5&year=2026"
        )
        self.assertEqual(monthly.status_code, status.HTTP_200_OK)
        self.assertEqual(len(monthly.data["data"]), 2)

    def test_employee_department_shift_late_early_missing_reports(self):
        for url in [
            "/api/reports/attendance/employees/",
            "/api/reports/attendance/departments/",
            "/api/reports/attendance/shifts/",
            "/api/reports/attendance/present-absent/",
        ]:
            res = self.client.get(url)
            self.assertEqual(res.status_code, status.HTTP_200_OK, url)

        late = self.client.get("/api/reports/attendance/late-arrivals/")
        self.assertEqual(len(late.data["data"]["items"]), 1)

        early = self.client.get("/api/reports/attendance/early-checkouts/")
        self.assertEqual(len(early.data["data"]["items"]), 1)

        missing = self.client.get(
            "/api/reports/attendance/missing-punches/?missing_type=check_out"
        )
        self.assertEqual(len(missing.data["data"]["items"]), 1)
        self.assertEqual(
            missing.data["data"]["items"][0]["employee_code"], "EMP002"
        )

    def test_manager_scoped_to_team_and_employee_forbidden(self):
        self.client.force_authenticate(user=self.manager_user)
        res = self.client.get("/api/reports/attendance/summary/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["data"]["total_records"], 1)

        self.client.force_authenticate(user=self.emp_user)
        res_emp = self.client.get("/api/reports/attendance/summary/")
        self.assertEqual(res_emp.status_code, status.HTTP_403_FORBIDDEN)

    def test_attendance_csv_and_xlsx_exports(self):
        csv_res = self.client.get(
            f"/api/reports/attendance/daily/?date={self.target_date.isoformat()}&export=csv"
        )
        self.assertEqual(csv_res.status_code, status.HTTP_200_OK)
        self.assertIn("text/csv", csv_res["Content-Type"])
        self.assertIn(b"EMP001", csv_res.content)
        self.assertNotIn(b"EMP003", csv_res.content)

        xlsx_res = self.client.get(
            "/api/reports/attendance/monthly/?month=5&year=2026&export=xlsx"
        )
        self.assertEqual(xlsx_res.status_code, status.HTTP_200_OK)
        self.assertIn(
            "spreadsheetml.sheet",
            xlsx_res["Content-Type"],
        )

        bad_export = self.client.get(
            "/api/reports/attendance/daily/?export=pdf"
        )
        self.assertEqual(bad_export.status_code, status.HTTP_400_BAD_REQUEST)

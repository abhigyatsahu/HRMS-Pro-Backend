
from datetime import date, datetime, time
from zoneinfo import ZoneInfo
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.attendance.models import (
    Attendance,
    OrganizationHoliday,
)
from apps.attendance.tests.factories import (
    create_organization,
    create_branch,
    create_department,
    create_designation,
    create_employee,
    create_test_user,
    create_shift,
    create_attendance_config,
)


class AttendanceSchedulingAPITests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.organization = create_organization(
            code="SCHED-API-ORG"
        )
        cls.branch = create_branch(cls.organization)
        cls.department = create_department(cls.organization)
        cls.designation = create_designation(cls.organization)

        cls.user = create_test_user(
            cls.organization,
            email="scheduling.api@test.com",
            role="ADMIN",
        )

        cls.employee = create_employee(
            cls.organization,
            cls.branch,
            cls.department,
            cls.designation,
            employee_code="SCHEDAPI001",
        )

        cls.shift = create_shift(
            cls.organization,
            code="API-GENERAL",
            name="API General Shift",
            start_time=time(9, 0),
            end_time=time(18, 0),
            grace_period_minutes=15,
        )

        cls.config = create_attendance_config(
            cls.organization,
            cls.shift,
            working_days=[
                "MON", "TUE", "WED", "THU", "FRI"
            ],
            timezone="Asia/Kolkata",
        )

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    @staticmethod
    def local_datetime(day, hour, minute=0):
        return datetime(
            day.year,
            day.month,
            day.day,
            hour,
            minute,
            tzinfo=ZoneInfo("Asia/Kolkata"),
        )

    def check_in(self, attendance_date):
        return self.client.post(
            "/api/attendance/check-in/",
            {
                "employee": str(self.employee.uuid),
                "attendance_date": attendance_date.isoformat(),
            },
            format="json",
        )

    def check_out(self, attendance_date):
        return self.client.post(
            "/api/attendance/check-out/",
            {
                "employee": str(self.employee.uuid),
                "attendance_date": attendance_date.isoformat(),
            },
            format="json",
        )

    @patch("apps.attendance.services.attendance.timezone.now")
    def test_check_in_api_returns_schedule_details(self, mock_now):
        attendance_date = date(2026, 3, 3)

        mock_now.return_value = self.local_datetime(
            attendance_date, 9, 10
        ).astimezone(ZoneInfo("UTC"))

        response = self.check_in(attendance_date)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["success"])

        attendance = Attendance.objects.get(
            employee=self.employee,
            attendance_date=attendance_date,
        )

        self.assertEqual(attendance.shift, self.shift)
        self.assertIsNotNone(attendance.scheduled_start)
        self.assertIsNotNone(attendance.scheduled_end)
        self.assertFalse(attendance.is_late)

        data = response.data["data"]
        self.assertEqual(data["shift"]["code"], self.shift.code)
        self.assertIsNotNone(data["scheduled_start"])
        self.assertIsNotNone(data["scheduled_end"])

    @patch("apps.attendance.services.attendance.timezone.now")
    def test_check_in_api_marks_late_employee(self, mock_now):
        attendance_date = date(2026, 3, 3)

        mock_now.return_value = self.local_datetime(
            attendance_date, 9, 16
        ).astimezone(ZoneInfo("UTC"))

        response = self.check_in(attendance_date)

        self.assertEqual(response.status_code, 200)

        attendance = Attendance.objects.get(
            employee=self.employee,
            attendance_date=attendance_date,
        )

        self.assertTrue(attendance.is_late)

    def test_check_in_api_rejects_weekly_off(self):
        # Sunday
        attendance_date = date(2026, 3, 8)

        response = self.check_in(attendance_date)

        self.assertEqual(response.status_code, 400)

        self.assertFalse(
            Attendance.objects.filter(
                employee=self.employee,
                attendance_date=attendance_date,
            ).exists()
        )

    def test_check_in_api_rejects_organization_holiday(self):
        attendance_date = date(2026, 3, 3)

        OrganizationHoliday.objects.create(
            organization=self.organization,
            name="Test Holiday",
            holiday_date=attendance_date,
            is_active=True,
        )

        response = self.check_in(attendance_date)

        self.assertEqual(response.status_code, 400)

        self.assertFalse(
            Attendance.objects.filter(
                employee=self.employee,
                attendance_date=attendance_date,
            ).exists()
        )

    def test_check_in_api_rejects_missing_active_config(self):
        self.config.delete()

        response = self.check_in(date(2026, 3, 3))

        self.assertEqual(response.status_code, 400)

    @patch("apps.attendance.services.attendance.timezone.now")
    def test_check_out_api_marks_early_checkout(self, mock_now):
        attendance_date = date(2026, 3, 3)

        mock_now.return_value = self.local_datetime(
            attendance_date, 9, 0
        ).astimezone(ZoneInfo("UTC"))

        check_in_response = self.check_in(attendance_date)

        self.assertEqual(check_in_response.status_code, 200)

        mock_now.return_value = self.local_datetime(
            attendance_date, 17, 59
        ).astimezone(ZoneInfo("UTC"))

        response = self.check_out(attendance_date)

        self.assertEqual(response.status_code, 200)

        attendance = Attendance.objects.get(
            employee=self.employee,
            attendance_date=attendance_date,
        )

        self.assertIsNotNone(attendance.check_out)
        self.assertTrue(attendance.is_early_checkout)
        self.assertIsNotNone(attendance.work_duration)

        self.assertTrue(
            response.data["data"]["is_early_checkout"]
        )

    @patch("apps.attendance.services.attendance.timezone.now")
    def test_check_out_api_at_scheduled_end_is_not_early(
        self, mock_now
    ):
        attendance_date = date(2026, 3, 3)

        mock_now.return_value = self.local_datetime(
            attendance_date, 9, 0
        ).astimezone(ZoneInfo("UTC"))

        self.assertEqual(
            self.check_in(attendance_date).status_code,
            200,
        )

        mock_now.return_value = self.local_datetime(
            attendance_date, 18, 0
        ).astimezone(ZoneInfo("UTC"))

        response = self.check_out(attendance_date)

        self.assertEqual(response.status_code, 200)

        attendance = Attendance.objects.get(
            employee=self.employee,
            attendance_date=attendance_date,
        )

        self.assertFalse(attendance.is_early_checkout)

    def test_check_out_api_rejects_checkout_without_check_in(self):
        attendance_date = date(2026, 3, 3)

        response = self.check_out(attendance_date)

        self.assertEqual(response.status_code, 400)

    def test_check_in_api_rejects_invalid_date(self):
        response = self.client.post(
            "/api/attendance/check-in/",
            {
                "employee": str(self.employee.uuid),
                "attendance_date": "03-03-2026",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_check_in_api_rejects_missing_employee(self):
        response = self.client.post(
            "/api/attendance/check-in/",
            {
                "attendance_date": "2026-03-03",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)


    def test_check_in_api_rejects_employee_from_another_organization(self):
        other_org = create_organization(code="OTHER-SCHED-ORG")
        other_branch = create_branch(other_org)
        other_department = create_department(other_org)
        other_designation = create_designation(other_org)

        other_employee = create_employee(
            other_org,
            other_branch,
            other_department,
            other_designation,
            employee_code="OTHER-SCHED-001",
        )

        response = self.client.post(
            "/api/attendance/check-in/",
            {
                "employee": str(other_employee.uuid),
                "attendance_date": "2026-03-03",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 403)

        self.assertFalse(
            Attendance.objects.filter(employee=other_employee).exists()
        )

    def test_check_out_api_rejects_employee_from_another_organization(self):
        other_org = create_organization(code="OTHER-CHECKOUT-ORG")
        other_branch = create_branch(other_org)
        other_department = create_department(other_org)
        other_designation = create_designation(other_org)

        other_employee = create_employee(
            other_org,
            other_branch,
            other_department,
            other_designation,
            employee_code="OTHER-CHECKOUT-001",
        )

        response = self.client.post(
            "/api/attendance/check-out/",
            {
                "employee": str(other_employee.uuid),
                "attendance_date": "2026-03-03",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 403)

    def test_super_admin_can_access_employee_from_another_organization(self):
        super_admin = create_test_user(
            None,
            email="superadmin.scheduling@test.com",
            role="SUPER_ADMIN",
        )
        self.client.force_authenticate(user=super_admin)

        other_org = create_organization(code="SUPERADMIN-ORG")
        other_branch = create_branch(other_org)
        other_department = create_department(other_org)
        other_designation = create_designation(other_org)

        other_employee = create_employee(
            other_org,
            other_branch,
            other_department,
            other_designation,
            employee_code="SUPERADMIN-001",
        )

        other_shift = create_shift(
            other_org,
            code="SUPERADMIN-SHIFT",
        )
        create_attendance_config(other_org, other_shift)

        attendance_date = date(2026, 3, 3)

        with patch(
            "apps.attendance.services.attendance.timezone.now"
        ) as mock_now:
            mock_now.return_value = self.local_datetime(
                attendance_date, 9, 0
            ).astimezone(ZoneInfo("UTC"))

            response = self.client.post(
                "/api/attendance/check-in/",
                {
                    "employee": str(other_employee.uuid),
                    "attendance_date": attendance_date.isoformat(),
                },
                format="json",
            )

        self.assertEqual(response.status_code, 200)

        self.assertTrue(
            Attendance.objects.filter(
                employee=other_employee,
                attendance_date=attendance_date,
            ).exists()
        )

    def test_check_in_api_rejects_future_attendance_date(self):
        future_date = date(2027, 1, 1)

        response = self.check_in(future_date)

        self.assertEqual(response.status_code, 400)

        self.assertFalse(
            Attendance.objects.filter(
                employee=self.employee,
                attendance_date=future_date,
            ).exists()
        )

    def test_check_out_api_rejects_future_attendance_date(self):
        future_date = date(2027, 1, 1)

        response = self.check_out(future_date)

        self.assertEqual(response.status_code, 400)

    def test_overnight_checkout_api_updates_previous_attendance(self):
        overnight_shift = create_shift(
            self.organization,
            name="Night Shift",
            code="NIGHT",
            start_time=time(22, 0),
            end_time=time(6, 0),
            grace_period_minutes=15,
        )

        self.config.default_shift = overnight_shift
        self.config.save(update_fields=["default_shift"])

        attendance_date = date(2026, 3, 3)

        check_in_time = self.local_datetime(attendance_date, 22, 0)
        check_out_time = self.local_datetime(
            date(2026, 3, 4),
            6,
            0,
        )

        # Patch only while making the API requests.
        with patch(
                "apps.attendance.services.attendance.timezone.now",
                return_value=check_in_time,
        ):
            check_in_response = self.check_in(attendance_date)

        self.assertEqual(check_in_response.status_code, 200)

        with patch(
                "apps.attendance.services.attendance.timezone.now",
                return_value=check_out_time,
        ):
            check_out_response = self.client.post(
                "/api/attendance/check-out/",
                {
                    "employee": str(self.employee.uuid),
                },
                format="json",
            )

        self.assertEqual(check_out_response.status_code, 200)

        attendance = Attendance.objects.get(
            employee=self.employee,
            attendance_date=attendance_date,
        )

        self.assertIsNotNone(attendance.check_out)
        self.assertFalse(attendance.is_early_checkout)

from datetime import date, time

from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.attendance.models import (
    Attendance,
    EmployeeShiftAssignment,
    Shift,
)
from apps.departments.models import Department
from apps.designations.models import Designation
from apps.employees.models import Employee
from apps.organization.models import Branch, Organization


class AttendanceConfigAndFixesTests(APITestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Att Org", code="ATTORG")
        self.other_org = Organization.objects.create(name="Other Org", code="OTHATT")
        self.branch = Branch.objects.create(
            organization=self.org, name="HQ", code="HQ1"
        )
        self.dept = Department.objects.create(
            organization=self.org, name="Eng", code="ENG"
        )
        self.desig = Designation.objects.create(
            organization=self.org, name="SWE", code="SWE", level=1
        )
        self.admin = User.objects.create_user(
            username="att_admin",
            email="att_admin@example.com",
            password="Password123!",
            role=User.Role.ADMIN,
            organization=self.org,
        )
        self.hr = User.objects.create_user(
            username="att_hr",
            email="att_hr@example.com",
            password="Password123!",
            role=User.Role.HR_MANAGER,
            organization=self.org,
        )
        self.emp_user = User.objects.create_user(
            username="att_emp",
            email="att_emp@example.com",
            password="Password123!",
            role=User.Role.EMPLOYEE,
            organization=self.org,
        )
        self.emp = Employee.objects.create(
            user=self.emp_user,
            organization=self.org,
            branch=self.branch,
            department=self.dept,
            designation=self.desig,
            employee_code="ATT001",
            first_name="Alex",
            last_name="Ray",
            joining_date=date(2025, 1, 1),
            employment_type="FULL TIME",
        )
        self.shift = Shift.objects.create(
            organization=self.org,
            name="Day Shift",
            code="DAY",
            start_time=time(9, 0),
            end_time=time(18, 0),
        )

    def test_shift_and_holiday_crud_and_tenant_scoping(self):
        self.client.force_authenticate(user=self.hr)
        create_resp = self.client.post(
            "/api/attendance/shifts/",
            {
                "organization_uuid": str(self.org.uuid),
                "name": "Night Shift",
                "code": "NIGHT",
                "start_time": "22:00:00",
                "end_time": "06:00:00",
                "grace_period_minutes": 10,
            },
            format="json",
        )
        self.assertEqual(create_resp.status_code, status.HTTP_201_CREATED)
        self.assertTrue(create_resp.data["data"]["is_overnight"])

        cross_resp = self.client.post(
            "/api/attendance/holidays/",
            {
                "organization_uuid": str(self.other_org.uuid),
                "name": "Cross Holiday",
                "holiday_date": "2026-08-15",
            },
            format="json",
        )
        self.assertEqual(cross_resp.status_code, status.HTTP_403_FORBIDDEN)

        holiday_resp = self.client.post(
            "/api/attendance/holidays/",
            {
                "organization_uuid": str(self.org.uuid),
                "name": "Independence Day",
                "holiday_date": "2026-08-15",
            },
            format="json",
        )
        self.assertEqual(holiday_resp.status_code, status.HTTP_201_CREATED)

        self.client.force_authenticate(user=self.emp_user)
        self.assertEqual(
            self.client.get("/api/attendance/shifts/").status_code,
            status.HTTP_200_OK,
        )

        self.client.force_authenticate(user=self.hr)
        shift_uuid = create_resp.data["data"]["uuid"]
        patch_shift = self.client.patch(
            f"/api/attendance/shifts/{shift_uuid}/",
            {"name": "Updated Night Shift", "grace_period_minutes": 20},
            format="json",
        )
        self.assertEqual(patch_shift.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_shift.data["data"]["name"], "Updated Night Shift")

        put_shift = self.client.put(
            f"/api/attendance/shifts/{shift_uuid}/",
            {
                "name": "Revised Night Shift",
                "code": "NIGHT",
                "start_time": "21:30:00",
                "end_time": "05:30:00",
                "grace_period_minutes": 15,
                "is_active": True,
            },
            format="json",
        )
        self.assertEqual(put_shift.status_code, status.HTTP_200_OK)
        self.assertEqual(put_shift.data["data"]["name"], "Revised Night Shift")

        config_resp = self.client.post(
            "/api/attendance/config/",
            {
                "timezone": "Asia/Kolkata",
                "working_days": ["MON", "TUE", "WED", "THU", "FRI"],
                "default_shift_uuid": str(self.shift.uuid),
            },
            format="json",
        )
        self.assertEqual(config_resp.status_code, status.HTTP_201_CREATED)
        config_uuid = config_resp.data["data"]["uuid"]

        config_patch = self.client.patch(
            f"/api/attendance/config/{config_uuid}/",
            {"working_days": ["MON", "TUE", "WED", "THU", "FRI", "SAT"]},
            format="json",
        )
        self.assertEqual(config_patch.status_code, status.HTTP_200_OK)
        self.assertEqual(len(config_patch.data["data"]["working_days"]), 6)

        self.client.force_authenticate(user=self.emp_user)
        self.assertEqual(
            self.client.post(
                "/api/attendance/holidays/",
                {
                    "organization_uuid": str(self.org.uuid),
                    "name": "Emp Holiday",
                    "holiday_date": "2026-09-01",
                },
                format="json",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_invalid_uuid_filter_and_checkout_return_400(self):
        self.client.force_authenticate(user=self.admin)
        list_resp = self.client.get("/api/attendance/?employee=bad-uuid")
        self.assertEqual(list_resp.status_code, status.HTTP_400_BAD_REQUEST)

        checkout_resp = self.client.post(
            "/api/attendance/check-out/",
            {"employee": "bad-uuid"},
            format="json",
        )
        self.assertEqual(checkout_resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_open_ended_shift_assignment_overlap_detected(self):
        EmployeeShiftAssignment.objects.create(
            employee=self.emp,
            shift=self.shift,
            effective_from=date(2026, 2, 1),
            effective_to=date(2026, 2, 10),
            assigned_by=self.admin,
        )
        open_ended = EmployeeShiftAssignment(
            employee=self.emp,
            shift=self.shift,
            effective_from=date(2026, 1, 15),
            effective_to=None,
            assigned_by=self.admin,
        )
        with self.assertRaises(DjangoValidationError):
            open_ended.clean()

    def test_attendance_update_blocks_unauthorized_employee_reassignment(self):
        other_emp = Employee.objects.create(
            organization=self.other_org,
            branch=Branch.objects.create(
                organization=self.other_org, name="OB", code="OB1"
            ),
            department=Department.objects.create(
                organization=self.other_org, name="OD", code="OD1"
            ),
            designation=Designation.objects.create(
                organization=self.other_org, name="ODes", code="ODS1", level=1
            ),
            employee_code="OTH999",
            first_name="Other",
            last_name="Emp",
            joining_date=date(2025, 1, 1),
            employment_type="FULL TIME",
        )
        record = Attendance.objects.create(
            employee=self.emp,
            attendance_date=timezone.localdate(),
            status="PRESENT",
        )
        self.client.force_authenticate(user=self.admin)
        resp = self.client.patch(
            f"/api/attendance/{record.uuid}/",
            {"employee": str(other_emp.uuid)},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

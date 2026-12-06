from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient
from apps.attendance.tests.factories import (
    create_shift,
    create_attendance_config,
)
from apps.attendance.models import Attendance

from .factories import (
    create_attendance,
    create_branch,
    create_department,
    create_designation,
    create_employee,
    create_organization,
)


User = get_user_model()


class AttendanceAPITests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.organization = create_organization()
        cls.branch = create_branch(cls.organization)
        cls.department = create_department(cls.organization)
        cls.designation = create_designation(cls.organization)
        cls.user = User.objects.create_user(
            username="attendance_admin",
            email="attendance_admin@test.com",
            password="TestPassword123!",
            organization=cls.organization,
            role="ADMIN",
        )
        cls.shift = create_shift(
            cls.organization,
        )

        cls.attendance_config = create_attendance_config(
            organization=cls.organization,
            default_shift=cls.shift,
            working_days=[
                "MON",
                "TUE",
                "WED",
                "THU",
                "FRI",
                "SAT",
                "SUN",
            ],
        )

        cls.employee = create_employee(
            cls.organization,
            cls.branch,
            cls.department,
            cls.designation,
        )

        cls.second_employee = create_employee(
            cls.organization,
            cls.branch,
            cls.department,
            cls.designation,
            employee_code="ATT002",
            first_name="Second",
        )

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(
            user=self.user
        )

    def test_list_attendance(self):
        create_attendance(
            self.employee,
            date(2026, 4, 1),
        )

        response = self.client.get(
            "/api/attendance/"
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertTrue(
            response.data["success"]
        )

        self.assertEqual(
            len(response.data["data"]["items"]),
            1,
        )

    def test_list_attendance_is_paginated(self):
        create_attendance(
            self.employee,
            date(2026, 4, 2),
        )

        response = self.client.get(
            "/api/attendance/"
        )

        pagination = response.data["data"]["pagination"]

        self.assertIn(
            "page",
            pagination,
        )

        self.assertIn(
            "page_size",
            pagination,
        )

        self.assertIn(
            "total_items",
            pagination,
        )

        self.assertIn(
            "total_pages",
            pagination,
        )

    def test_create_attendance(self):
        response = self.client.post(
            "/api/attendance/",
            {
                "employee": str(self.employee.uuid),
                "attendance_date": "2026-04-03",
                "status": "PRESENT",
                "remarks": "Normal working day.",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            201,
        )

        self.assertTrue(
            response.data["success"]
        )

        self.assertEqual(
            Attendance.objects.filter(
                employee=self.employee,
                attendance_date=date(2026, 4, 3),
            ).count(),
            1,
        )

    def test_create_attendance_rejects_duplicate(self):
        create_attendance(
            self.employee,
            date(2026, 4, 4),
        )

        response = self.client.post(
            "/api/attendance/",
            {
                "employee": str(self.employee.uuid),
                "attendance_date": "2026-04-04",
                "status": "PRESENT",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            400,
        )

    def test_get_attendance_detail(self):
        attendance = create_attendance(
            self.employee,
            date(2026, 4, 5),
        )

        response = self.client.get(
            f"/api/attendance/{attendance.uuid}/"
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertEqual(
            response.data["data"]["uuid"],
            str(attendance.uuid),
        )

    def test_get_nonexistent_attendance(self):
        import uuid

        response = self.client.get(
            f"/api/attendance/{uuid.uuid4()}/"
        )

        self.assertEqual(
            response.status_code,
            404,
        )

    def test_update_attendance(self):
        attendance = create_attendance(
            self.employee,
            date(2026, 4, 6),
        )

        response = self.client.put(
            f"/api/attendance/{attendance.uuid}/",
            {
                "employee": str(self.employee.uuid),
                "attendance_date": "2026-04-06",
                "status": "HALF_DAY",
                "remarks": "Half day.",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        attendance.refresh_from_db()

        self.assertEqual(
            attendance.status,
            "HALF_DAY",
        )

    def test_patch_attendance(self):
        attendance = create_attendance(
            self.employee,
            date(2026, 4, 7),
        )

        response = self.client.patch(
            f"/api/attendance/{attendance.uuid}/",
            {
                "remarks": "Updated remark.",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        attendance.refresh_from_db()

        self.assertEqual(
            attendance.remarks,
            "Updated remark.",
        )

    def test_delete_attendance(self):
        attendance = create_attendance(
            self.employee,
            date(2026, 4, 8),
        )

        response = self.client.delete(
            f"/api/attendance/{attendance.uuid}/"
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        attendance.refresh_from_db()

        self.assertTrue(
            attendance.is_deleted
        )

    def test_deleted_attendance_is_not_in_list(self):
        attendance = create_attendance(
            self.employee,
            date(2026, 4, 9),
        )

        attendance.delete()

        response = self.client.get(
            "/api/attendance/"
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        items = response.data["data"]["items"]

        self.assertEqual(
            len(items),
            0,
        )

    def test_restore_attendance(self):
        attendance = create_attendance(
            self.employee,
            date(2026, 4, 10),
        )

        attendance.delete()

        response = self.client.post(
            f"/api/attendance/{attendance.uuid}/restore/"
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        attendance.refresh_from_db()

        self.assertFalse(
            attendance.is_deleted
        )

    def test_filter_by_employee(self):
        create_attendance(
            self.employee,
            date(2026, 4, 11),
        )

        create_attendance(
            self.second_employee,
            date(2026, 4, 11),
        )

        response = self.client.get(
            "/api/attendance/",
            {
                "employee": str(
                    self.employee.uuid
                )
            },
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        items = response.data["data"]["items"]

        self.assertEqual(
            len(items),
            1,
        )

        self.assertEqual(
            items[0]["employee"]["uuid"],
            str(self.employee.uuid),
        )

    def test_filter_by_date(self):
        create_attendance(
            self.employee,
            date(2026, 4, 12),
        )

        response = self.client.get(
            "/api/attendance/",
            {
                "date": "2026-04-12"
            },
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertEqual(
            len(response.data["data"]["items"]),
            1,
        )

    def test_filter_by_status(self):
        create_attendance(
            self.employee,
            date(2026, 4, 13),
            status="ABSENT",
        )

        response = self.client.get(
            "/api/attendance/",
            {
                "status": "ABSENT"
            },
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        items = response.data["data"]["items"]

        self.assertEqual(
            len(items),
            1,
        )

        self.assertEqual(
            items[0]["status"],
            "ABSENT",
        )

    def test_check_in(self):
        response = self.client.post(
            "/api/attendance/check-in/",
            {
                "employee": str(
                    self.employee.uuid
                ),
                "attendance_date": "2026-04-14",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        attendance = Attendance.objects.get(
            employee=self.employee,
            attendance_date=date(2026, 4, 14),
        )

        self.assertIsNotNone(
            attendance.check_in
        )

        self.assertEqual(
            attendance.status,
            "PRESENT",
        )

    def test_check_in_twice(self):
        self.client.post(
            "/api/attendance/check-in/",
            {
                "employee": str(
                    self.employee.uuid
                ),
                "attendance_date": "2026-04-15",
            },
            format="json",
        )

        response = self.client.post(
            "/api/attendance/check-in/",
            {
                "employee": str(
                    self.employee.uuid
                ),
                "attendance_date": "2026-04-15",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            400,
        )

    def test_check_out_without_check_in(self):
        create_attendance(
            self.employee,
            date(2026, 4, 16),
        )

        response = self.client.post(
            "/api/attendance/check-out/",
            {
                "employee": str(
                    self.employee.uuid
                ),
                "attendance_date": "2026-04-16",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            400,
        )

    def test_check_out(self):
        self.client.post(
            "/api/attendance/check-in/",
            {
                "employee": str(
                    self.employee.uuid
                ),
                "attendance_date": "2026-04-17",
            },
            format="json",
        )

        response = self.client.post(
            "/api/attendance/check-out/",
            {
                "employee": str(
                    self.employee.uuid
                ),
                "attendance_date": "2026-04-17",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        attendance = Attendance.objects.get(
            employee=self.employee,
            attendance_date=date(2026, 4, 17),
        )

        self.assertIsNotNone(
            attendance.check_in
        )

        self.assertIsNotNone(
            attendance.check_out
        )

        self.assertIsNotNone(
            attendance.work_duration
        )

    def test_unauthenticated_request_is_rejected(self):
        client = APIClient()

        response = client.get(
            "/api/attendance/"
        )

        self.assertEqual(
            response.status_code,
            401,
        )

    def test_create_attendance_rejects_employee_from_another_organization(self):
        other_organization = create_organization(
            code="OTHER-ORG",
            name="Other Organization",
        )
        other_branch = create_branch(other_organization)
        other_department = create_department(other_organization)
        other_designation = create_designation(other_organization)

        other_employee = create_employee(
            other_organization,
            other_branch,
            other_department,
            other_designation,
            employee_code="OTHER001",
        )

        response = self.client.post(
            "/api/attendance/",
            {
                "employee": str(other_employee.uuid),
                "attendance_date": "2026-04-18",
                "status": "PRESENT",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 403)

        self.assertFalse(
            Attendance.objects.filter(
                employee=other_employee,
                attendance_date=date(2026, 4, 18),
            ).exists()
        )
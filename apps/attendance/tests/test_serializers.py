from datetime import date, timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.attendance.models import Attendance
from apps.attendance.serializers import (
    AttendanceCreateSerializer,
    AttendanceSerializer,
    AttendanceUpdateSerializer,
)

from .factories import (
    create_attendance,
    create_branch,
    create_department,
    create_designation,
    create_employee,
    create_organization,
)


class AttendanceSerializerTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.organization = create_organization()
        cls.branch = create_branch(cls.organization)
        cls.department = create_department(cls.organization)
        cls.designation = create_designation(cls.organization)

        cls.employee = create_employee(
            cls.organization,
            cls.branch,
            cls.department,
            cls.designation,
        )

    def test_read_serializer_returns_nested_employee(self):
        attendance = create_attendance(
            self.employee,
            date(2026, 1, 10),
        )

        serializer = AttendanceSerializer(attendance)

        data = serializer.data

        self.assertEqual(
            data["employee"]["uuid"],
            str(self.employee.uuid),
        )

        self.assertEqual(
            data["employee"]["employee_code"],
            self.employee.employee_code,
        )

    def test_create_serializer_accepts_employee_uuid(self):
        serializer = AttendanceCreateSerializer(
            data={
                "employee": str(self.employee.uuid),
                "attendance_date": "2026-01-10",
                "status": "PRESENT",
            }
        )

        self.assertTrue(
            serializer.is_valid(),
            serializer.errors,
        )

        self.assertEqual(
            serializer.validated_data["employee"],
            self.employee,
        )

    def test_create_serializer_rejects_invalid_employee(self):
        import uuid

        serializer = AttendanceCreateSerializer(
            data={
                "employee": str(uuid.uuid4()),
                "attendance_date": "2026-01-10",
                "status": "PRESENT",
            }
        )

        self.assertFalse(serializer.is_valid())

        self.assertIn(
            "employee",
            serializer.errors,
        )

    def test_create_serializer_rejects_future_date(self):
        future_date = timezone.localdate() + timedelta(days=1)

        serializer = AttendanceCreateSerializer(
            data={
                "employee": str(self.employee.uuid),
                "attendance_date": future_date,
                "status": "PRESENT",
            }
        )

        self.assertFalse(serializer.is_valid())

        self.assertIn(
            "attendance_date",
            serializer.errors,
        )

    def test_create_serializer_rejects_duplicate_attendance(self):
        create_attendance(
            self.employee,
            date(2026, 1, 10),
        )

        serializer = AttendanceCreateSerializer(
            data={
                "employee": str(self.employee.uuid),
                "attendance_date": "2026-01-10",
                "status": "PRESENT",
            }
        )

        self.assertFalse(serializer.is_valid())

        self.assertIn(
            "attendance_date",
            serializer.errors,
        )

    def test_create_serializer_rejects_invalid_check_times(self):
        serializer = AttendanceCreateSerializer(
            data={
                "employee": str(self.employee.uuid),
                "attendance_date": "2026-01-10",
                "check_in": "2026-01-10T18:00:00Z",
                "check_out": "2026-01-10T09:00:00Z",
                "status": "PRESENT",
            }
        )

        self.assertFalse(serializer.is_valid())

        self.assertIn(
            "check_out",
            serializer.errors,
        )

    def test_create_serializer_accepts_valid_check_times(self):
        serializer = AttendanceCreateSerializer(
            data={
                "employee": str(self.employee.uuid),
                "attendance_date": "2026-01-10",
                "check_in": "2026-01-10T09:00:00Z",
                "check_out": "2026-01-10T18:00:00Z",
                "status": "PRESENT",
            }
        )

        self.assertTrue(
            serializer.is_valid(),
            serializer.errors,
        )

    def test_update_serializer_allows_same_employee_and_date(self):
        attendance = create_attendance(
            self.employee,
            date(2026, 1, 10),
        )

        serializer = AttendanceUpdateSerializer(
            instance=attendance,
            data={
                "attendance_date": "2026-01-10",
                "status": "PRESENT",
            },
            partial=True,
        )

        self.assertTrue(
            serializer.is_valid(),
            serializer.errors,
        )

    def test_update_serializer_rejects_duplicate_date(self):
        attendance = create_attendance(
            self.employee,
            date(2026, 1, 10),
        )

        create_attendance(
            self.employee,
            date(2026, 1, 11),
        )

        serializer = AttendanceUpdateSerializer(
            instance=attendance,
            data={
                "attendance_date": "2026-01-11",
            },
            partial=True,
        )

        self.assertFalse(serializer.is_valid())

        self.assertIn(
            "attendance_date",
            serializer.errors,
        )
from datetime import date

from django.test import TestCase

from apps.attendance.models import Attendance

from .factories import (
    create_attendance,
    create_branch,
    create_department,
    create_designation,
    create_employee,
    create_organization,
)


class AttendanceModelTests(TestCase):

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

    def test_attendance_creation(self):
        attendance = create_attendance(
            self.employee,
            attendance_date=date(2026, 1, 10),
        )

        self.assertIsNotNone(attendance.uuid)
        self.assertEqual(attendance.employee, self.employee)
        self.assertEqual(
            attendance.attendance_date,
            date(2026, 1, 10),
        )
        self.assertEqual(attendance.status, "PRESENT")
        self.assertFalse(attendance.is_late)
        self.assertFalse(attendance.is_early_checkout)

    def test_full_string_representation(self):
        attendance = create_attendance(
            self.employee,
            attendance_date=date(2026, 1, 10),
        )

        self.assertEqual(
            str(attendance),
            f"{self.employee.employee_code} - "
            f"2026-01-10 - PRESENT",
        )

    def test_default_status_is_present(self):
        attendance = Attendance.objects.create(
            employee=self.employee,
            attendance_date=date(2026, 1, 11),
        )

        self.assertEqual(attendance.status, "PRESENT")

    def test_attendance_uuid_is_unique(self):
        first = create_attendance(
            self.employee,
            attendance_date=date(2026, 1, 12),
        )

        second_employee = create_employee(
            self.organization,
            self.branch,
            self.department,
            self.designation,
            employee_code="ATT002",
        )

        second = create_attendance(
            second_employee,
            attendance_date=date(2026, 1, 12),
        )

        self.assertNotEqual(first.uuid, second.uuid)

    def test_soft_delete_fields_exist(self):
        attendance = create_attendance(
            self.employee,
            attendance_date=date(2026, 1, 13),
        )

        self.assertFalse(attendance.is_deleted)
        self.assertIsNone(attendance.deleted_at)
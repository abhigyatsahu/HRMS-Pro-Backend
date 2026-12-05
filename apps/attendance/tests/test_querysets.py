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


class AttendanceQuerySetTests(TestCase):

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

        cls.second_employee = create_employee(
            cls.organization,
            cls.branch,
            cls.department,
            cls.designation,
            employee_code="ATT002",
        )

        create_attendance(
            cls.employee,
            date(2026, 1, 1),
            status="PRESENT",
        )

        create_attendance(
            cls.employee,
            date(2026, 1, 2),
            status="ABSENT",
        )

        create_attendance(
            cls.employee,
            date(2026, 1, 3),
            status="ON_LEAVE",
        )

        create_attendance(
            cls.employee,
            date(2026, 1, 4),
            status="PRESENT",
            is_late=True,
        )

        create_attendance(
            cls.second_employee,
            date(2026, 1, 1),
            status="PRESENT",
        )

    def test_for_employee(self):
        records = Attendance.objects.for_employee(self.employee)

        self.assertEqual(records.count(), 4)

        for record in records:
            self.assertEqual(record.employee, self.employee)

    def test_for_date(self):
        records = Attendance.objects.for_date(
            date(2026, 1, 1)
        )

        self.assertEqual(records.count(), 2)

    def test_for_date_range(self):
        records = Attendance.objects.for_date_range(
            date(2026, 1, 1),
            date(2026, 1, 2),
        )

        self.assertEqual(records.count(), 3)

    def test_by_status(self):
        records = Attendance.objects.by_status("ABSENT")

        self.assertEqual(records.count(), 1)
        self.assertEqual(records.first().status, "ABSENT")

    def test_present(self):
        records = Attendance.objects.present()

        self.assertEqual(records.count(), 3)

    def test_absent(self):
        records = Attendance.objects.absent()

        self.assertEqual(records.count(), 1)

    def test_on_leave(self):
        records = Attendance.objects.on_leave()

        self.assertEqual(records.count(), 1)

    def test_late(self):
        records = Attendance.objects.late()

        self.assertEqual(records.count(), 1)

    def test_early_checkout(self):
        attendance = create_attendance(
            self.employee,
            date(2026, 1, 5),
            is_early_checkout=True,
        )

        records = Attendance.objects.early_checkout()

        self.assertEqual(records.count(), 1)
        self.assertEqual(records.first(), attendance)
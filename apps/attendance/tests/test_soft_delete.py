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


class AttendanceSoftDeleteTests(TestCase):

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

    def test_delete_soft_deletes_attendance(self):
        attendance = create_attendance(
            self.employee,
            date(2026, 2, 1),
        )

        attendance.delete()

        self.assertTrue(
            Attendance.all_objects.get(
                pk=attendance.pk
            ).is_deleted
        )

        self.assertFalse(
            Attendance.objects.filter(
                pk=attendance.pk
            ).exists()
        )

    def test_deleted_at_is_set(self):
        attendance = create_attendance(
            self.employee,
            date(2026, 2, 2),
        )

        attendance.delete()

        deleted = Attendance.all_objects.get(
            pk=attendance.pk
        )

        self.assertIsNotNone(deleted.deleted_at)

    def test_restore_attendance(self):
        attendance = create_attendance(
            self.employee,
            date(2026, 2, 3),
        )

        attendance.delete()

        attendance.restore()

        restored = Attendance.objects.get(
            pk=attendance.pk
        )

        self.assertFalse(restored.is_deleted)
        self.assertIsNone(restored.deleted_at)

    def test_deleted_records_are_available_in_all_objects(self):
        attendance = create_attendance(
            self.employee,
            date(2026, 2, 4),
        )

        attendance.delete()

        self.assertEqual(
            Attendance.all_objects.filter(
                pk=attendance.pk
            ).count(),
            1,
        )

        self.assertEqual(
            Attendance.objects.filter(
                pk=attendance.pk
            ).count(),
            0,
        )
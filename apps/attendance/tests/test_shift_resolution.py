
from datetime import date

from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.attendance.services.shift_resolution import (
    ShiftResolutionService,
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
    create_designation_shift_assignment,
    create_employee_shift_assignment,
)


class ShiftResolutionServiceTests(TestCase):

    def setUp(self):
        self.organization = create_organization()
        self.branch = create_branch(self.organization)
        self.department = create_department(self.organization)
        self.designation = create_designation(self.organization)

        self.employee = create_employee(
            organization=self.organization,
            branch=self.branch,
            department=self.department,
            designation=self.designation,
        )

        self.admin = create_test_user(self.organization)

        self.default_shift = create_shift(
            self.organization,
            code="GENERAL",
            name="General Shift",
        )

        self.designation_shift = create_shift(
            self.organization,
            code="NIGHT",
            name="Night Shift",
        )

        self.employee_shift = create_shift(
            self.organization,
            code="SPECIAL",
            name="Special Shift",
        )

        create_attendance_config(
            organization=self.organization,
            default_shift=self.default_shift,
        )

        self.attendance_date = date(2026, 12, 7)

    def test_organization_default_shift_is_resolved(self):
        result = ShiftResolutionService.resolve_shift_details(
            employee=self.employee,
            attendance_date=self.attendance_date,
        )

        self.assertEqual(result["shift"], self.default_shift)
        self.assertEqual(result["source"], "ORGANIZATION")

    def test_designation_shift_overrides_organization_default(self):
        create_designation_shift_assignment(
            organization=self.organization,
            designation=self.designation,
            shift=self.designation_shift,
            effective_from=date(2026, 12, 1),
        )

        result = ShiftResolutionService.resolve_shift_details(
            employee=self.employee,
            attendance_date=self.attendance_date,
        )

        self.assertEqual(result["shift"], self.designation_shift)
        self.assertEqual(result["source"], "DESIGNATION")

    def test_employee_shift_overrides_designation_and_organization(self):
        create_designation_shift_assignment(
            organization=self.organization,
            designation=self.designation,
            shift=self.designation_shift,
            effective_from=date(2026, 12, 1),
        )

        create_employee_shift_assignment(
            employee=self.employee,
            shift=self.employee_shift,
            assigned_by=self.admin,
            effective_from=date(2026, 12, 1),
        )

        result = ShiftResolutionService.resolve_shift_details(
            employee=self.employee,
            attendance_date=self.attendance_date,
        )

        self.assertEqual(result["shift"], self.employee_shift)
        self.assertEqual(result["source"], "EMPLOYEE")

    def test_expired_employee_assignment_falls_back_to_designation(self):
        create_designation_shift_assignment(
            organization=self.organization,
            designation=self.designation,
            shift=self.designation_shift,
            effective_from=date(2026, 12, 1),
        )

        create_employee_shift_assignment(
            employee=self.employee,
            shift=self.employee_shift,
            assigned_by=self.admin,
            effective_from=date(2026, 12, 1),
            effective_to=date(2026, 12, 5),
        )

        result = ShiftResolutionService.resolve_shift_details(
            employee=self.employee,
            attendance_date=self.attendance_date,
        )

        self.assertEqual(result["shift"], self.designation_shift)
        self.assertEqual(result["source"], "DESIGNATION")

    def test_expired_designation_assignment_falls_back_to_organization(self):
        create_designation_shift_assignment(
            organization=self.organization,
            designation=self.designation,
            shift=self.designation_shift,
            effective_from=date(2026, 12, 1),
            effective_to=date(2026, 12, 5),
        )

        result = ShiftResolutionService.resolve_shift_details(
            employee=self.employee,
            attendance_date=self.attendance_date,
        )

        self.assertEqual(result["shift"], self.default_shift)
        self.assertEqual(result["source"], "ORGANIZATION")

    def test_missing_organization_config_raises_error(self):
        from apps.attendance.models import OrganizationAttendanceConfig

        OrganizationAttendanceConfig.objects.all().delete()

        with self.assertRaises(ValidationError):
            ShiftResolutionService.resolve_shift(
                employee=self.employee,
                attendance_date=self.attendance_date,
            )

    def test_inactive_employee_raises_error(self):
        self.employee.is_active = False
        self.employee.save(update_fields=["is_active"])

        with self.assertRaises(ValidationError):
            ShiftResolutionService.resolve_shift(
                employee=self.employee,
                attendance_date=self.attendance_date,
            )

    def test_deleted_employee_raises_error(self):
        self.employee.delete()

        with self.assertRaises(ValidationError):
            ShiftResolutionService.resolve_shift(
                employee=self.employee,
                attendance_date=self.attendance_date,
            )

    def test_inactive_assigned_shift_raises_error(self):
        create_designation_shift_assignment(
            organization=self.organization,
            designation=self.designation,
            shift=self.designation_shift,
            effective_from=date(2026, 12, 1),
        )

        self.designation_shift.is_active = False
        self.designation_shift.save(update_fields=["is_active"])

        with self.assertRaises(ValidationError):
            ShiftResolutionService.resolve_shift(
                employee=self.employee,
                attendance_date=self.attendance_date,
            )

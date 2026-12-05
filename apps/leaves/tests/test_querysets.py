
from datetime import date, timedelta

from django.test import TestCase

from apps.common.choices.leave import (
    LeaveStatusChoices,
    LeaveTypeChoices,
)
from apps.leaves.models import Leave
from apps.employees.models import Employee
from apps.departments.models import Department
from apps.designations.models import Designation
from apps.organization.models import Branch, Organization


class LeaveQuerySetTests(TestCase):
    """
    Tests for LeaveQuerySet filtering methods.

    The tests use a Leave record created in setUp.
    Employee fixture setup is intentionally isolated in
    _create_employee() so it can match your Employee model.
    """

    @classmethod
    def setUpTestData(cls):
        cls.organization = Organization.objects.create(
            name="Test Technologies",
            code="TEST",
        )

        cls.branch = Branch.objects.create(
            organization=cls.organization,
            name="Bhilai Branch",
            code="BHL",
        )

        cls.department = Department.objects.create(
            organization=cls.organization,
            name="Engineering",
            code="ENG",
            is_active=True,
        )

        cls.designation = Designation.objects.create(
            organization=cls.organization,
            name="Software Engineer",
            code="SE",
            level=1,
            is_active=True,
        )

        cls.employee = Employee.objects.create(
            organization=cls.organization,
            branch=cls.branch,
            department=cls.department,
            designation=cls.designation,
            employee_code="EMP0001",
            first_name="Abhigyat",
            last_name="Sahu",
            work_email="abhigyat@test.com",
            phone="9876543210",
            joining_date=date(2026, 6, 15),
            employment_type="FULL TIME",
            employment_status="ACTIVE",
            is_active=True,
        )
        cls.today = date.today()

        cls.pending_leave = Leave.objects.create(
            employee=cls.employee,
            leave_type=LeaveTypeChoices.CASUAL,
            start_date=cls.today + timedelta(days=2),
            end_date=cls.today + timedelta(days=3),
            total_days=2,
            reason="Personal work",
            status=LeaveStatusChoices.PENDING,
        )

        cls.approved_leave = Leave.objects.create(
            employee=cls.employee,
            leave_type=LeaveTypeChoices.SICK,
            start_date=cls.today + timedelta(days=5),
            end_date=cls.today + timedelta(days=5),
            total_days=1,
            reason="Medical appointment",
            status=LeaveStatusChoices.APPROVED,
        )

        cls.rejected_leave = Leave.objects.create(
            employee=cls.employee,
            leave_type=LeaveTypeChoices.EARNED,
            start_date=cls.today + timedelta(days=7),
            end_date=cls.today + timedelta(days=8),
            total_days=2,
            reason="Personal trip",
            status=LeaveStatusChoices.REJECTED,
        )

        cls.cancelled_leave = Leave.objects.create(
            employee=cls.employee,
            leave_type=LeaveTypeChoices.UNPAID,
            start_date=cls.today + timedelta(days=10),
            end_date=cls.today + timedelta(days=10),
            total_days=1,
            reason="Other",
            status=LeaveStatusChoices.CANCELLED,
        )

    @classmethod
    def _create_employee(cls):
        """
        Replace this method with the Employee creation setup
        used by your existing employee tests.
        """
        raise NotImplementedError(
            "Connect this helper to your Employee test fixture."
        )

    def test_for_employee(self):
        result = Leave.objects.for_employee(self.employee)

        self.assertEqual(result.count(), 4)

    def test_for_status(self):
        result = Leave.objects.for_status(
            LeaveStatusChoices.PENDING
        )

        self.assertEqual(list(result), [self.pending_leave])

    def test_for_leave_type(self):
        result = Leave.objects.for_leave_type(
            LeaveTypeChoices.SICK
        )

        self.assertEqual(list(result), [self.approved_leave])

    def test_for_date_matches_leave_covering_date(self):
        target_date = self.today + timedelta(days=2)

        result = Leave.objects.for_date(target_date)

        self.assertIn(self.pending_leave, result)

    def test_for_date_excludes_leave_outside_range(self):
        target_date = self.today + timedelta(days=4)

        result = Leave.objects.for_date(target_date)

        self.assertNotIn(self.pending_leave, result)

    def test_for_date_range_finds_overlapping_leave(self):
        start = self.today + timedelta(days=3)
        end = self.today + timedelta(days=6)

        result = Leave.objects.for_date_range(start, end)

        self.assertIn(self.pending_leave, result)
        self.assertIn(self.approved_leave, result)
        self.assertNotIn(self.rejected_leave, result)

    def test_pending(self):
        self.assertEqual(
            list(Leave.objects.pending()),
            [self.pending_leave],
        )

    def test_approved(self):
        self.assertEqual(
            list(Leave.objects.approved()),
            [self.approved_leave],
        )

    def test_rejected(self):
        self.assertEqual(
            list(Leave.objects.rejected()),
            [self.rejected_leave],
        )

    def test_cancelled(self):
        self.assertEqual(
            list(Leave.objects.cancelled()),
            [self.cancelled_leave],
        )

    def test_deleted_leave_is_hidden_by_default_manager(self):
        self.pending_leave.delete()

        self.assertFalse(
            Leave.objects.filter(pk=self.pending_leave.pk).exists()
        )

        self.assertTrue(
            Leave.all_objects.filter(pk=self.pending_leave.pk).exists()
        )

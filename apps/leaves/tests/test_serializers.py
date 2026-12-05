
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase

from types import SimpleNamespace
from rest_framework.test import APIRequestFactory
from apps.common.choices.leave import (
    LeaveStatusChoices,
    LeaveTypeChoices,
)
from apps.departments.models import Department
from apps.designations.models import Designation
from apps.employees.models import Employee
from apps.leaves.models import Leave
from apps.leaves.serializers import (
    LeaveCreateSerializer,
    LeaveReviewSerializer,
    LeaveSerializer,
    LeaveUpdateSerializer,
)
from apps.organization.models import Organization, Branch


class LeaveSerializerTests(TestCase):

    def get_serializer_context(self):
        return {
            "request": SimpleNamespace(user=self.reviewer)
        }

    @classmethod
    def setUpTestData(cls):
        cls.organization = Organization.objects.create(
            name="Serializer Test Organization",
            code="SER-ORG",
        )

        cls.branch = Branch.objects.create(
            organization=cls.organization,
            name="Serializer Test Branch",
            code="SER-BR",
        )

        cls.department = Department.objects.create(
            organization=cls.organization,
            name="Serializer Test Department",
            code="SER-DEP",
        )

        cls.designation = Designation.objects.create(
            organization=cls.organization,
            name="Serializer Test Designation",
            code="SER-DES",
        )

        cls.employee = Employee.objects.create(
            organization=cls.organization,
            branch=cls.branch,
            department=cls.department,
            designation=cls.designation,
            first_name="Test",
            last_name="Employee",
            work_email="serializer.employee@example.com",
            phone="9876543210",
            joining_date=date(2025, 1, 1),
        )

        cls.reviewer = get_user_model().objects.create_user(
            username="serializer_reviewer",
            email="serializer.reviewer@example.com",
            password="TestPassword123!",
            role="HR_MANAGER",
            organization=cls.organization,
        )

    def get_valid_data(self, **overrides):
        start_date = date.today() + timedelta(days=10)

        data = {
            "employee": str(self.employee.uuid),
            "leave_type": LeaveTypeChoices.CASUAL,
            "start_date": start_date.isoformat(),
            "end_date": (start_date + timedelta(days=2)).isoformat(),
            "reason": "Personal work",
        }
        data.update(overrides)
        return data

    def test_valid_leave_data(self):
        serializer = LeaveCreateSerializer(
            data=self.get_valid_data(),
            context=self.get_serializer_context(),
        )

        self.assertTrue(
            serializer.is_valid(),
            msg=str(serializer.errors),
        )

    def test_invalid_leave_type(self):
        serializer = LeaveCreateSerializer(
            data=self.get_valid_data(leave_type="INVALID"),
            context=self.get_serializer_context(),
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("leave_type", serializer.errors)

    def test_end_date_before_start_date(self):
        start_date = date.today() + timedelta(days=10)

        serializer = LeaveCreateSerializer(
            data=self.get_valid_data(
                start_date=(start_date + timedelta(days=2)).isoformat(),
                end_date=start_date.isoformat(),
            ),
            context=self.get_serializer_context(),
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("end_date", serializer.errors)

    def test_employee_is_required(self):
        data = self.get_valid_data()
        data.pop("employee")

        serializer = LeaveCreateSerializer(data=data,context=self.get_serializer_context(),)

        self.assertFalse(serializer.is_valid())
        self.assertIn("employee", serializer.errors)

    def test_status_is_not_writable_on_create(self):
        serializer = LeaveCreateSerializer(
            data=self.get_valid_data(
                status=LeaveStatusChoices.APPROVED
            ),
            context=self.get_serializer_context(),
        )

        self.assertTrue(
            serializer.is_valid(),
            msg=str(serializer.errors),
        )

        self.assertNotIn("status", serializer.validated_data)

    def test_review_fields_are_not_writable_on_create(self):
        serializer = LeaveCreateSerializer(
            data=self.get_valid_data(
                reviewed_by=str(self.reviewer.pk),
                reviewer_remarks="Approved",
            ),
            context=self.get_serializer_context(),
        )

        self.assertTrue(
            serializer.is_valid(),
            msg=str(serializer.errors),
        )

        self.assertNotIn("reviewed_by", serializer.validated_data)
        self.assertNotIn(
            "reviewer_remarks",
            serializer.validated_data,
        )

    def test_total_days_is_not_writable_on_create(self):
        serializer = LeaveCreateSerializer(
            data=self.get_valid_data(total_days=999),
            context=self.get_serializer_context(),
        )

        self.assertTrue(
            serializer.is_valid(),
            msg=str(serializer.errors),
        )

        self.assertNotIn("total_days", serializer.validated_data)

    def test_serialized_total_days_and_pending_status(self):
        start_date = date.today() + timedelta(days=10)

        leave = Leave.objects.create(
            employee=self.employee,
            leave_type=LeaveTypeChoices.CASUAL,
            start_date=start_date,
            end_date=start_date + timedelta(days=2),
            total_days=3,
            reason="Personal work",
        )

        serializer = LeaveSerializer(leave)

        self.assertEqual(serializer.data["total_days"], 3)
        self.assertEqual(
            serializer.data["status"],
            LeaveStatusChoices.PENDING,
        )

    def test_employee_details_are_serialized(self):
        start_date = date.today() + timedelta(days=10)

        leave = Leave.objects.create(
            employee=self.employee,
            leave_type=LeaveTypeChoices.CASUAL,
            start_date=start_date,
            end_date=start_date,
            total_days=1,
            reason="Personal work",
        )

        serializer = LeaveSerializer(leave)

        self.assertEqual(
            str(serializer.data["employee"]["uuid"]),
            str(self.employee.uuid),
        )
        self.assertEqual(
            serializer.data["employee"]["full_name"],
            "Test Employee",
        )

    def test_update_serializer_rejects_invalid_date_range(self):
        start_date = date.today() + timedelta(days=10)

        leave = Leave.objects.create(
            employee=self.employee,
            leave_type=LeaveTypeChoices.CASUAL,
            start_date=start_date,
            end_date=start_date + timedelta(days=2),
            total_days=3,
            reason="Personal work",
        )

        serializer = LeaveUpdateSerializer(
            instance=leave,
            data={
                "start_date": (start_date + timedelta(days=3)).isoformat(),
                "end_date": start_date.isoformat(),
            },
            partial=True,
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("end_date", serializer.errors)

    def test_update_serializer_rejects_non_pending_leave(self):
        start_date = date.today() + timedelta(days=10)

        leave = Leave.objects.create(
            employee=self.employee,
            leave_type=LeaveTypeChoices.CASUAL,
            start_date=start_date,
            end_date=start_date,
            total_days=1,
            reason="Personal work",
            status=LeaveStatusChoices.APPROVED,
        )

        serializer = LeaveUpdateSerializer(
            instance=leave,
            data={"reason": "Updated reason"},
            partial=True,
        )

        self.assertFalse(serializer.is_valid())

    def test_reject_review_requires_remarks(self):
        serializer = LeaveReviewSerializer(
            data={"reviewer_remarks": "   "},
            context={"action": "reject"},
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("reviewer_remarks", serializer.errors)

    def test_approve_review_allows_blank_remarks(self):
        serializer = LeaveReviewSerializer(
            data={"reviewer_remarks": ""},
            context={"action": "approve"},
        )

        self.assertTrue(
            serializer.is_valid(),
            msg=str(serializer.errors),
        )

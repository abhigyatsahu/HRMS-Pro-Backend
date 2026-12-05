from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.common.choices.leave import (
    LeaveStatusChoices,
    LeaveTypeChoices,
)
from apps.departments.models import Department
from apps.designations.models import Designation
from apps.employees.models import Employee
from apps.leaves.models import Leave
from apps.leaves.services import LeaveService
from apps.organization.models import Branch, Organization


User = get_user_model()


class LeaveSoftDeleteTests(TestCase):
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

        cls.hr_user = User.objects.create_user(
            username="leave_hr",
            email="leave.hr@test.com",
            password="TestPassword123!",
            role="HR_MANAGER",
            organization=cls.organization,
        )

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(user=self.hr_user)

        self.start_date = date.today() + timedelta(days=10)
        self.end_date = self.start_date + timedelta(days=2)

    def create_leave(self, **overrides):
        data = {
            "employee": self.employee,
            "leave_type": LeaveTypeChoices.CASUAL,
            "start_date": self.start_date,
            "end_date": self.end_date,
            "total_days": 3,
            "reason": "Personal work",
            "status": LeaveStatusChoices.PENDING,
        }
        data.update(overrides)
        return Leave.objects.create(**data)

    # -------------------------------------------------------------------------
    # Model & QuerySet Level Tests
    # -------------------------------------------------------------------------

    def test_soft_delete_default(self):
        leave = self.create_leave()
        self.assertFalse(leave.is_deleted)
        self.assertIsNone(leave.deleted_at)

    def test_instance_delete_soft_deletes(self):
        leave = self.create_leave()
        uuid = leave.uuid

        deleted_count, details = leave.delete()

        self.assertEqual(deleted_count, 1)
        leave.refresh_from_db()
        self.assertTrue(leave.is_deleted)
        self.assertIsNotNone(leave.deleted_at)

        # Record still exists in database via all_objects
        self.assertTrue(Leave.all_objects.filter(uuid=uuid).exists())
        # Record is excluded from default manager
        self.assertFalse(Leave.objects.filter(uuid=uuid).exists())

    def test_instance_restore(self):
        leave = self.create_leave()
        leave.delete()

        self.assertTrue(leave.is_deleted)
        self.assertIsNotNone(leave.deleted_at)

        leave.restore()

        self.assertFalse(leave.is_deleted)
        self.assertIsNone(leave.deleted_at)
        self.assertTrue(Leave.objects.filter(uuid=leave.uuid).exists())

    def test_queryset_bulk_delete_soft_deletes(self):
        leave1 = self.create_leave(
            start_date=date.today() + timedelta(days=5),
            end_date=date.today() + timedelta(days=6),
        )
        leave2 = self.create_leave(
            start_date=date.today() + timedelta(days=15),
            end_date=date.today() + timedelta(days=16),
        )

        queryset = Leave.objects.filter(pk__in=[leave1.pk, leave2.pk])
        deleted_count, _ = queryset.delete()

        self.assertEqual(deleted_count, 2)
        leave1.refresh_from_db()
        leave2.refresh_from_db()

        self.assertTrue(leave1.is_deleted)
        self.assertTrue(leave2.is_deleted)
        self.assertEqual(Leave.objects.filter(pk__in=[leave1.pk, leave2.pk]).count(), 0)
        self.assertEqual(Leave.all_objects.filter(pk__in=[leave1.pk, leave2.pk]).count(), 2)

    def test_deleted_and_not_deleted_queryset_methods(self):
        leave = self.create_leave()
        self.assertTrue(
            Leave.objects.not_deleted().filter(uuid=leave.uuid).exists()
        )

        leave.delete()

        self.assertTrue(
            Leave.all_objects.deleted().filter(uuid=leave.uuid).exists()
        )
        self.assertFalse(
            Leave.all_objects.not_deleted().filter(uuid=leave.uuid).exists()
        )

    # -------------------------------------------------------------------------
    # Service Level Tests
    # -------------------------------------------------------------------------

    def test_service_delete_leave_soft_deletes(self):
        leave = self.create_leave()
        LeaveService.delete_leave(leave=leave)

        self.assertFalse(Leave.objects.filter(pk=leave.pk).exists())
        self.assertTrue(
            Leave.all_objects.filter(pk=leave.pk, is_deleted=True).exists()
        )

    def test_service_delete_rejects_approved_leave(self):
        leave = self.create_leave(status=LeaveStatusChoices.APPROVED)

        with self.assertRaises(ValidationError):
            LeaveService.delete_leave(leave=leave)

        self.assertTrue(Leave.objects.filter(pk=leave.pk).exists())

    def test_service_restore_leave(self):
        leave = self.create_leave()
        leave.delete()

        restored_leave = LeaveService.restore_leave(leave=leave)

        self.assertFalse(restored_leave.is_deleted)
        self.assertIsNone(restored_leave.deleted_at)
        self.assertTrue(Leave.objects.filter(pk=leave.pk).exists())

    def test_service_restore_already_active_leave_fails(self):
        leave = self.create_leave()

        with self.assertRaises(ValidationError):
            LeaveService.restore_leave(leave=leave)

    def test_service_restore_overlapping_leave_fails(self):
        leave1 = self.create_leave(
            start_date=self.start_date,
            end_date=self.end_date,
        )
        leave1.delete()

        # Create active overlapping leave
        self.create_leave(
            start_date=self.start_date,
            end_date=self.end_date,
            status=LeaveStatusChoices.APPROVED,
        )

        with self.assertRaises(ValidationError):
            LeaveService.restore_leave(leave=leave1)

    # -------------------------------------------------------------------------
    # API Level Tests
    # -------------------------------------------------------------------------

    def test_api_delete_leave_soft_deletes(self):
        leave = self.create_leave()

        response = self.client.delete(f"/api/leaves/{leave.uuid}/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(Leave.objects.filter(pk=leave.pk).exists())
        self.assertTrue(
            Leave.all_objects.filter(pk=leave.pk, is_deleted=True).exists()
        )

    def test_api_list_excludes_deleted_leaves(self):
        leave = self.create_leave()

        response = self.client.get("/api/leaves/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        items = response.data["data"]["items"]
        self.assertTrue(any(item["uuid"] == str(leave.uuid) for item in items))

        leave.delete()

        response = self.client.get("/api/leaves/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        items = response.data["data"]["items"]
        self.assertFalse(any(item["uuid"] == str(leave.uuid) for item in items))

    def test_api_retrieve_deleted_leave_returns_404(self):
        leave = self.create_leave()

        response = self.client.get(f"/api/leaves/{leave.uuid}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        leave.delete()

        response = self.client.get(f"/api/leaves/{leave.uuid}/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_api_restore_soft_deleted_leave(self):
        leave = self.create_leave()
        leave.delete()

        response = self.client.post(f"/api/leaves/{leave.uuid}/restore/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        leave.refresh_from_db()
        self.assertFalse(leave.is_deleted)
        self.assertIsNone(leave.deleted_at)
        self.assertTrue(Leave.objects.filter(uuid=leave.uuid).exists())

    def test_api_restore_active_leave_returns_400(self):
        leave = self.create_leave()

        response = self.client.post(f"/api/leaves/{leave.uuid}/restore/")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            response.data["message"],
            "Leave request is already active.",
        )

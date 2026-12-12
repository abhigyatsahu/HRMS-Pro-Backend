
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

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
from django.db import transaction

from apps.notifications.models import Notification

User = get_user_model()


class LeaveServiceTests(TestCase):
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

        cls.reviewer = User.objects.create_user(
            username="leave_reviewer",
            email="reviewer@test.com",
            password="TestPassword123!",
            role="HR_MANAGER",
            organization=cls.organization,
        )

    def setUp(self):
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

    def create_user(self, *, username, email, role="EMPLOYEE"):
        return User.objects.create_user(
            username=username,
            email=email,
            password="TestPassword123!",
            role=role,
            organization=self.organization,
            is_email_verified=True,
        )

    def create_manager(self):
        manager_user = self.create_user(
            username="leave_manager",
            email="manager@test.com",
            role="MANAGER",
        )

        manager = Employee.objects.create(
            organization=self.organization,
            branch=self.branch,
            department=self.department,
            designation=self.designation,
            employee_code="MGR0001",
            first_name="Test",
            last_name="Manager",
            work_email="manager@test.com",
            phone="9876543211",
            joining_date=date(2026, 6, 15),
            employment_type="FULL TIME",
            employment_status="ACTIVE",
            is_active=True,
            user=manager_user,
        )

        return manager, manager_user

    def link_employee_user(self):
        employee_user = self.create_user(
            username="leave_employee",
            email="employee@test.com",
        )

        self.employee.user = employee_user
        self.employee.save(update_fields=["user"])

        return employee_user

    def test_create_leave_calculates_total_days(self):
        leave = LeaveService.create_leave(
            validated_data={
                "employee": self.employee,
                "leave_type": LeaveTypeChoices.CASUAL,
                "start_date": self.start_date,
                "end_date": self.end_date,
                "reason": "Personal work",
            }
        )

        self.assertEqual(leave.total_days, 3)
        self.assertEqual(leave.status, LeaveStatusChoices.PENDING)
        self.assertTrue(
            Leave.objects.filter(pk=leave.pk).exists()
        )

    def test_create_leave_rejects_end_date_before_start_date(self):
        with self.assertRaises(ValidationError):
            LeaveService.create_leave(
                validated_data={
                    "employee": self.employee,
                    "leave_type": LeaveTypeChoices.CASUAL,
                    "start_date": self.end_date,
                    "end_date": self.start_date,
                    "reason": "Personal work",
                }
            )

    def test_create_leave_rejects_overlapping_request(self):
        self.create_leave()

        with self.assertRaises(ValidationError):
            LeaveService.create_leave(
                validated_data={
                    "employee": self.employee,
                    "leave_type": LeaveTypeChoices.SICK,
                    "start_date": self.start_date + timedelta(days=1),
                    "end_date": self.end_date + timedelta(days=1),
                    "reason": "Medical appointment",
                }
            )

    def test_create_leave_allows_non_overlapping_request(self):
        self.create_leave()

        next_start = self.end_date + timedelta(days=1)

        leave = LeaveService.create_leave(
            validated_data={
                "employee": self.employee,
                "leave_type": LeaveTypeChoices.SICK,
                "start_date": next_start,
                "end_date": next_start + timedelta(days=1),
                "reason": "Medical appointment",
            }
        )

        self.assertEqual(leave.total_days, 2)

    def test_update_pending_leave_recalculates_total_days(self):
        leave = self.create_leave()
        new_end_date = self.end_date + timedelta(days=2)

        updated_leave = LeaveService.update_leave(
            leave=leave,
            validated_data={"end_date": new_end_date},
        )

        self.assertEqual(updated_leave.end_date, new_end_date)
        self.assertEqual(updated_leave.total_days, 5)

    def test_update_rejects_non_pending_leave(self):
        leave = self.create_leave(
            status=LeaveStatusChoices.APPROVED,
        )

        with self.assertRaises(ValidationError):
            LeaveService.update_leave(
                leave=leave,
                validated_data={"reason": "Updated reason"},
            )

    def test_delete_leave_soft_deletes_request(self):
        leave = self.create_leave()

        LeaveService.delete_leave(leave=leave)

        self.assertFalse(
            Leave.objects.filter(pk=leave.pk).exists()
        )
        self.assertTrue(
            Leave.all_objects.filter(
                pk=leave.pk,
                is_deleted=True,
            ).exists()
        )

    def test_delete_rejects_approved_leave(self):
        leave = self.create_leave(
            status=LeaveStatusChoices.APPROVED,
        )

        with self.assertRaises(ValidationError):
            LeaveService.delete_leave(leave=leave)

        self.assertTrue(
            Leave.objects.filter(pk=leave.pk).exists()
        )

    def test_restore_deleted_leave(self):
        leave = self.create_leave()
        leave.delete()

        restored_leave = LeaveService.restore_leave(leave=leave)

        self.assertFalse(restored_leave.is_deleted)
        self.assertTrue(
            Leave.objects.filter(pk=leave.pk).exists()
        )

    def test_approve_pending_leave(self):
        leave = self.create_leave()

        reviewed_leave = LeaveService.approve_leave(
            leave=leave,
            reviewer=self.reviewer,
            remarks="Approved by HR.",
        )

        self.assertEqual(
            reviewed_leave.status,
            LeaveStatusChoices.APPROVED,
        )
        self.assertEqual(reviewed_leave.reviewed_by, self.reviewer)
        self.assertIsNotNone(reviewed_leave.reviewed_at)

    def test_employee_cannot_approve_own_leave(self):
        applicant = User.objects.create_user(
            username="leave_applicant",
            email="applicant@test.com",
            password="TestPassword123!",
            role="EMPLOYEE",
            organization=self.organization,
        )

        self.employee.user = applicant
        self.employee.save(update_fields=["user"])

        leave = self.create_leave()

        with self.assertRaises(ValidationError):
            LeaveService.approve_leave(
                leave=leave,
                reviewer=applicant,
                remarks="Self approval",
            )

        leave.refresh_from_db()

        self.assertEqual(leave.status, LeaveStatusChoices.PENDING)
        self.assertIsNone(leave.reviewed_by)
        self.assertIsNone(leave.reviewed_at)

    def test_employee_cannot_reject_own_leave(self):
        applicant = User.objects.create_user(
            username="leave_applicant_reject",
            email="applicant.reject@test.com",
            password="TestPassword123!",
            role="EMPLOYEE",
            organization=self.organization,
        )

        self.employee.user = applicant
        self.employee.save(update_fields=["user"])

        leave = self.create_leave()

        with self.assertRaises(ValidationError):
            LeaveService.reject_leave(
                leave=leave,
                reviewer=applicant,
                remarks="Self rejection",
            )

        leave.refresh_from_db()

        self.assertEqual(leave.status, LeaveStatusChoices.PENDING)
        self.assertIsNone(leave.reviewed_by)
        self.assertIsNone(leave.reviewed_at)

    def test_reject_pending_leave_requires_remarks(self):
        leave = self.create_leave()

        with self.assertRaises(ValidationError):
            LeaveService.reject_leave(
                leave=leave,
                reviewer=self.reviewer,
                remarks="   ",
            )

    def test_reject_pending_leave_with_remarks(self):
        leave = self.create_leave()

        reviewed_leave = LeaveService.reject_leave(
            leave=leave,
            reviewer=self.reviewer,
            remarks="Insufficient leave balance.",
        )

        self.assertEqual(
            reviewed_leave.status,
            LeaveStatusChoices.REJECTED,
        )
        self.assertEqual(
            reviewed_leave.reviewer_remarks,
            "Insufficient leave balance.",
        )

    def test_cancel_pending_leave(self):
        leave = self.create_leave()

        cancelled_leave = LeaveService.cancel_leave(leave=leave)

        self.assertEqual(
            cancelled_leave.status,
            LeaveStatusChoices.CANCELLED,
        )

    def test_cancel_rejected_leave_is_not_allowed(self):
        leave = self.create_leave(
            status=LeaveStatusChoices.REJECTED,
        )

        with self.assertRaises(ValidationError):
            LeaveService.cancel_leave(leave=leave)

    def test_create_leave_notifies_reporting_manager(self):
        manager, manager_user = self.create_manager()

        self.employee.reporting_manager = manager
        self.employee.save(update_fields=["reporting_manager"])

        with self.captureOnCommitCallbacks(execute=True):
            leave = LeaveService.create_leave(
                validated_data={
                    "employee": self.employee,
                    "leave_type": LeaveTypeChoices.CASUAL,
                    "start_date": self.start_date,
                    "end_date": self.end_date,
                    "reason": "Personal work",
                }
            )

        notification = Notification.objects.get(
            recipient=manager_user,
            notification_type=Notification.NotificationType.LEAVE,
        )

        self.assertEqual(notification.title, "New Leave Application")
        self.assertIn(str(leave.start_date), notification.message)

    def test_create_leave_without_manager_does_not_create_notification(self):
        with self.captureOnCommitCallbacks(execute=True):
            LeaveService.create_leave(
                validated_data={
                    "employee": self.employee,
                    "leave_type": LeaveTypeChoices.CASUAL,
                    "start_date": self.start_date,
                    "end_date": self.end_date,
                    "reason": "Personal work",
                }
            )

        self.assertFalse(
            Notification.objects.filter(
                notification_type=Notification.NotificationType.LEAVE
            ).exists()
        )

    def test_approve_leave_notifies_employee(self):
        employee_user = self.link_employee_user()
        leave = self.create_leave()

        with self.captureOnCommitCallbacks(execute=True):
            LeaveService.approve_leave(
                leave=leave,
                reviewer=self.reviewer,
                remarks="Approved by HR.",
            )

        notification = Notification.objects.get(
            recipient=employee_user,
            title="Leave Application Approved",
        )

        self.assertIn(str(leave.start_date), notification.message)

    def test_reject_leave_notifies_employee_with_remarks(self):
        employee_user = self.link_employee_user()
        leave = self.create_leave()

        with self.captureOnCommitCallbacks(execute=True):
            LeaveService.reject_leave(
                leave=leave,
                reviewer=self.reviewer,
                remarks="Insufficient leave balance.",
            )

        notification = Notification.objects.get(
            recipient=employee_user,
            title="Leave Application Rejected",
        )

        self.assertIn(
            "Insufficient leave balance.",
            notification.message,
        )

    def test_cancel_leave_notifies_reporting_manager(self):
        manager, manager_user = self.create_manager()

        self.employee.reporting_manager = manager
        self.employee.save(update_fields=["reporting_manager"])

        leave = self.create_leave()

        with self.captureOnCommitCallbacks(execute=True):
            LeaveService.cancel_leave(leave=leave)

        notification = Notification.objects.get(
            recipient=manager_user,
            title="Leave Application Cancelled",
        )

        self.assertIn(self.employee.full_name, notification.message)

    def test_approve_leave_without_linked_employee_user_does_not_notify(self):
        leave = self.create_leave()

        with self.captureOnCommitCallbacks(execute=True):
            LeaveService.approve_leave(
                leave=leave,
                reviewer=self.reviewer,
                remarks="Approved by HR.",
            )

        self.assertFalse(
            Notification.objects.filter(
                title="Leave Application Approved"
            ).exists()
        )

    def test_rolled_back_leave_does_not_create_notification(self):
        manager, manager_user = self.create_manager()

        self.employee.reporting_manager = manager
        self.employee.save(update_fields=["reporting_manager"])

        with self.captureOnCommitCallbacks(execute=True):
            with self.assertRaises(RuntimeError):
                with transaction.atomic():
                    LeaveService.create_leave(
                        validated_data={
                            "employee": self.employee,
                            "leave_type": LeaveTypeChoices.CASUAL,
                            "start_date": self.start_date,
                            "end_date": self.end_date,
                            "reason": "Personal work",
                        }
                    )
                    raise RuntimeError("Simulated transaction rollback")

        self.assertFalse(
            Notification.objects.filter(
                recipient=manager_user,
                title="New Leave Application",
            ).exists()
        )

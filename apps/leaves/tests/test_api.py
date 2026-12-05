
from datetime import date, timedelta

from django.contrib.auth import get_user_model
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
from apps.organization.models import Branch, Organization


User = get_user_model()


class LeaveAPITests(TestCase):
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
            username="leave_hr",
            email="leave.hr@test.com",
            password="TestPassword123!",
            role="HR_MANAGER",
            organization=cls.organization,
        )

        cls.other_organization = Organization.objects.create(
            name="Other Technologies",
            code="OTHER",
        )

        cls.other_user = User.objects.create_user(
            username="other_hr",
            email="other.hr@test.com",
            password="TestPassword123!",
            role="HR_MANAGER",
            organization=cls.other_organization,
        )

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(user=self.reviewer)

        self.list_url = "/api/leaves/"
        self.start_date = date.today() + timedelta(days=10)
        self.end_date = self.start_date + timedelta(days=2)

    def payload(self, **overrides):
        data = {
            "employee": str(self.employee.uuid),
            "leave_type": LeaveTypeChoices.CASUAL,
            "start_date": self.start_date.isoformat(),
            "end_date": self.end_date.isoformat(),
            "reason": "Personal work",
        }
        data.update(overrides)
        return data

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

    def create_manager(self, username="test_manager"):
        manager_user = User.objects.create_user(
            username=username,
            email=f"{username}@test.com",
            password="TestPassword123!",
            role="MANAGER",
            organization=self.organization,
        )

        manager_employee = Employee.objects.create(
            organization=self.organization,
            branch=self.branch,
            department=self.department,
            designation=self.designation,
            employee_code=f"MGR-{username}",
            first_name="Test",
            last_name="Manager",
            work_email=f"{username}@test.com",
            phone="9876543211",
            joining_date=date(2026, 6, 15),
            employment_type="FULL TIME",
            employment_status="ACTIVE",
            is_active=True,
            user=manager_user,
        )

        return manager_user, manager_employee

    def assign_employee_to_manager(self, manager_employee):
        self.employee.reporting_manager = manager_employee
        self.employee.save(update_fields=["reporting_manager"])

    def test_list_leaves_requires_authentication(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(self.list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_list_leaves(self):
        self.create_leave()

        response = self.client.get(self.list_url)
        print("STATUS:", response.status_code)
        print("RESPONSE:", response.data)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_create_leave(self):
        response = self.client.post(
            self.list_url,
            self.payload(),
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
            getattr(response, "data", response.content),
        )

        self.assertTrue(
            Leave.objects.filter(
                employee=self.employee,
                status=LeaveStatusChoices.PENDING,
            ).exists()
        )

    def test_create_leave_rejects_invalid_date_range(self):
        response = self.client.post(
            self.list_url,
            self.payload(
                start_date=self.end_date.isoformat(),
                end_date=self.start_date.isoformat(),
            ),
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_retrieve_leave(self):
        leave = self.create_leave()

        response = self.client.get(
            f"{self.list_url}{leave.uuid}/"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_update_pending_leave(self):
        leave = self.create_leave()
        new_end_date = self.end_date + timedelta(days=1)

        response = self.client.patch(
            f"{self.list_url}{leave.uuid}/",
            {"end_date": new_end_date.isoformat()},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            getattr(response, "data", response.content),
        )

        leave.refresh_from_db()
        self.assertEqual(leave.end_date, new_end_date)
        self.assertEqual(leave.total_days, 4)

    def test_delete_leave_soft_deletes_request(self):
        leave = self.create_leave()

        response = self.client.delete(
            f"{self.list_url}{leave.uuid}/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )
        self.assertFalse(
            Leave.objects.filter(pk=leave.pk).exists()
        )
        self.assertTrue(
            Leave.all_objects.filter(
                pk=leave.pk,
                is_deleted=True,
            ).exists()
        )

    def test_approve_leave(self):
        leave = self.create_leave()

        response = self.client.post(
            f"{self.list_url}{leave.uuid}/approve/",
            {"reviewer_remarks": "Approved by HR."},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            getattr(response, "data", response.content),
        )

        leave.refresh_from_db()
        self.assertEqual(
            leave.status,
            LeaveStatusChoices.APPROVED,
        )

    def test_reject_leave_requires_remarks(self):
        leave = self.create_leave()

        response = self.client.post(
            f"{self.list_url}{leave.uuid}/reject/",
            {"reviewer_remarks": ""},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        leave.refresh_from_db()
        self.assertEqual(
            leave.status,
            LeaveStatusChoices.PENDING,
        )

    def test_cancel_pending_leave(self):
        leave = self.create_leave()

        response = self.client.post(
            f"{self.list_url}{leave.uuid}/cancel/",
            {},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            getattr(response, "data", response.content),
        )

        leave.refresh_from_db()
        self.assertEqual(
            leave.status,
            LeaveStatusChoices.CANCELLED,
        )

    def test_other_organization_cannot_retrieve_leave(self):
        leave = self.create_leave()
        self.client.force_authenticate(user=self.other_user)

        response = self.client.get(
            f"{self.list_url}{leave.uuid}/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_manager_can_review_direct_report_leave(self):
        manager_user, manager_employee = self.create_manager()
        self.assign_employee_to_manager(manager_employee)

        leave = self.create_leave()

        self.client.force_authenticate(user=manager_user)

        response = self.client.post(
            f"{self.list_url}{leave.uuid}/approve/",
            {"reviewer_remarks": "Approved by manager."},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            getattr(response, "data", response.content),
        )

        leave.refresh_from_db()
        self.assertEqual(leave.status, LeaveStatusChoices.APPROVED)

    def test_manager_cannot_review_unrelated_employee_leave(self):
        manager_user, manager_employee = self.create_manager()
        leave = self.create_leave()

        # Employee is not assigned to this manager
        self.client.force_authenticate(user=manager_user)

        response = self.client.post(
            f"{self.list_url}{leave.uuid}/approve/",
            {"reviewer_remarks": "Approved."},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

        leave.refresh_from_db()
        self.assertEqual(leave.status, LeaveStatusChoices.PENDING)

    def test_manager_cannot_review_other_organization_leave(self):
        manager_user, manager_employee = self.create_manager()

        other_branch = Branch.objects.create(
            organization=self.other_organization,
            name="Other Branch",
            code="OTH-BR",
        )

        other_department = Department.objects.create(
            organization=self.other_organization,
            name="Other Department",
            code="OTH-DEP",
        )

        other_designation = Designation.objects.create(
            organization=self.other_organization,
            name="Other Designation",
            code="OTH-DES",
            level=1,
        )

        other_employee = Employee.objects.create(
            organization=self.other_organization,
            branch=other_branch,
            department=other_department,
            designation=other_designation,
            employee_code="OTHER-EMP-01",
            first_name="Other",
            last_name="Employee",
            work_email="other.employee@test.com",
            phone="9876543212",
            joining_date=date(2026, 6, 15),
            employment_type="FULL TIME",
            employment_status="ACTIVE",
            is_active=True,
        )

        leave = self.create_leave(employee=other_employee)

        self.client.force_authenticate(user=manager_user)

        response = self.client.post(
            f"{self.list_url}{leave.uuid}/approve/",
            {"reviewer_remarks": "Approved."},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

        leave.refresh_from_db()
        self.assertEqual(leave.status, LeaveStatusChoices.PENDING)

    def test_manager_without_employee_profile_cannot_review(self):
        manager_user = User.objects.create_user(
            username="manager_no_profile",
            email="manager.no.profile@test.com",
            password="TestPassword123!",
            role="MANAGER",
            organization=self.organization,
        )

        leave = self.create_leave()

        self.client.force_authenticate(user=manager_user)

        response = self.client.post(
            f"{self.list_url}{leave.uuid}/approve/",
            {"reviewer_remarks": "Approved."},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        leave.refresh_from_db()
        self.assertEqual(leave.status, LeaveStatusChoices.PENDING)

    def test_employee_cannot_review_leave(self):
        employee_user = User.objects.create_user(
            username="leave_employee",
            email="leave.employee@test.com",
            password="TestPassword123!",
            role="EMPLOYEE",
            organization=self.organization,
        )

        self.employee.user = employee_user
        self.employee.save(update_fields=["user"])

        leave = self.create_leave()

        self.client.force_authenticate(user=employee_user)

        response = self.client.post(
            f"{self.list_url}{leave.uuid}/approve/",
            {"reviewer_remarks": "Approved."},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        leave.refresh_from_db()
        self.assertEqual(leave.status, LeaveStatusChoices.PENDING)

    def test_employee_can_cancel_own_leave(self):
        employee_user = User.objects.create_user(
            username="leave_employee",
            email="leave.employee@test.com",
            password="TestPassword123!",
            role="EMPLOYEE",
            organization=self.organization,
        )

        self.employee.user = employee_user
        self.employee.save(update_fields=["user"])

        self.client.force_authenticate(user=employee_user)

        leave = self.create_leave(
            employee=self.employee,
            status=LeaveStatusChoices.PENDING,
        )

        response = self.client.post(
            f"/api/leaves/{leave.uuid}/cancel/"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        leave.refresh_from_db()

        self.assertEqual(
            leave.status,
            LeaveStatusChoices.CANCELLED,
        )

    def test_employee_cannot_cancel_other_employee_leave(self):
        employee_user = User.objects.create_user(
            username="leave_employee",
            email="leave.employee@test.com",
            password="TestPassword123!",
            role="EMPLOYEE",
            organization=self.organization,
        )

        self.employee.user = employee_user
        self.employee.save(update_fields=["user"])

        self.client.force_authenticate(user=employee_user)

        other_employee = Employee.objects.create(
            organization=self.organization,
            branch=self.branch,
            department=self.department,
            designation=self.designation,
            employee_code="EMP-OTHER-001",
            first_name="Other",
            last_name="Employee",
            work_email="otheremployee@test.com",
            phone="9876543212",
            joining_date=date(2026, 6, 15),
            employment_type="FULL TIME",
            employment_status="ACTIVE",
            is_active=True,
        )

        leave = self.create_leave(
            employee=other_employee,
            status=LeaveStatusChoices.PENDING,
        )

        response = self.client.post(
            f"/api/leaves/{leave.uuid}/cancel/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

        leave.refresh_from_db()

        self.assertEqual(
            leave.status,
            LeaveStatusChoices.PENDING,
        )

    def test_manager_can_cancel_direct_report_leave(self):
        manager_user, manager_employee = self.create_manager()

        self.assign_employee_to_manager(manager_employee)

        self.client.force_authenticate(user=manager_user)

        leave = self.create_leave(
            employee=self.employee,
            status=LeaveStatusChoices.PENDING,
        )

        response = self.client.post(
            f"/api/leaves/{leave.uuid}/cancel/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        leave.refresh_from_db()

        self.assertEqual(
            leave.status,
            LeaveStatusChoices.CANCELLED,
        )

    def test_manager_cannot_cancel_unrelated_employee_leave(self):
        manager_user, manager_employee = self.create_manager()

        self.client.force_authenticate(user=manager_user)

        unrelated_employee = Employee.objects.create(
            organization=self.organization,
            branch=self.branch,
            department=self.department,
            designation=self.designation,
            employee_code="EMP-UNRELATED-001",
            first_name="Unrelated",
            last_name="Employee",
            work_email="unrelated@test.com",
            phone="9876543213",
            joining_date=date(2026, 6, 15),
            employment_type="FULL TIME",
            employment_status="ACTIVE",
            is_active=True,
        )

        leave = self.create_leave(
            employee=unrelated_employee,
            status=LeaveStatusChoices.PENDING,
        )

        response = self.client.post(
            f"/api/leaves/{leave.uuid}/cancel/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        leave.refresh_from_db()

        self.assertEqual(
            leave.status,
            LeaveStatusChoices.PENDING,
        )

    def test_manager_without_employee_profile_cannot_cancel(self):
        manager_user = User.objects.create_user(
            username="manager_without_profile",
            email="manager_without_profile@test.com",
            password="TestPassword123!",
            role="MANAGER",
            organization=self.organization,
        )

        leave = self.create_leave(
            employee=self.employee,
            status=LeaveStatusChoices.PENDING,
        )

        self.client.force_authenticate(user=manager_user)

        response = self.client.post(
            f"/api/leaves/{leave.uuid}/cancel/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_hr_manager_can_cancel_leave_in_organization(self):
        self.client.force_authenticate(user=self.reviewer)

        leave = self.create_leave(
            employee=self.employee,
            status=LeaveStatusChoices.PENDING,
        )

        response = self.client.post(
            f"/api/leaves/{leave.uuid}/cancel/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        leave.refresh_from_db()

        self.assertEqual(
            leave.status,
            LeaveStatusChoices.CANCELLED,
        )

    def test_hr_manager_cannot_cancel_leave_from_other_organization(self):
        other_branch = Branch.objects.create(
            organization=self.other_organization,
            name="Other Branch",
            code="OTH-BR",
        )

        other_department = Department.objects.create(
            organization=self.other_organization,
            name="Other Department",
            code="OTH-DEP",
            is_active=True,
        )

        other_designation = Designation.objects.create(
            organization=self.other_organization,
            name="Other Designation",
            code="OTH-DES",
            level=1,
            is_active=True,
        )

        other_employee = Employee.objects.create(
            organization=self.other_organization,
            branch=other_branch,
            department=other_department,
            designation=other_designation,
            employee_code="OTHER-EMP-001",
            first_name="Foreign",
            last_name="Employee",
            work_email="foreignemployee@test.com",
            phone="9876543214",
            joining_date=date(2026, 6, 15),
            employment_type="FULL TIME",
            employment_status="ACTIVE",
            is_active=True,
        )

        leave = self.create_leave(
            employee=other_employee,
            status=LeaveStatusChoices.PENDING,
        )

        response = self.client.post(
            f"{self.list_url}{leave.uuid}/cancel/",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

        leave.refresh_from_db()

        self.assertEqual(
            leave.status,
            LeaveStatusChoices.PENDING,
        )

    def test_approved_leave_can_be_cancelled(self):
        leave = self.create_leave(
            employee=self.employee,
            status=LeaveStatusChoices.APPROVED,
        )

        response = self.client.post(
            f"/api/leaves/{leave.uuid}/cancel/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        leave.refresh_from_db()

        self.assertEqual(
            leave.status,
            LeaveStatusChoices.CANCELLED,
        )

    def test_rejected_leave_cannot_be_cancelled(self):
        leave = self.create_leave(
            employee=self.employee,
            status=LeaveStatusChoices.REJECTED,
        )

        response = self.client.post(
            f"/api/leaves/{leave.uuid}/cancel/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        leave.refresh_from_db()

        self.assertEqual(
            leave.status,
            LeaveStatusChoices.REJECTED,
        )





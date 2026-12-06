
from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.attendance.permissions import (
    get_attendance_queryset,
    can_manage_employee,
    can_perform_self_attendance, get_linked_employee,
)
from apps.attendance.tests.factories import (
    create_organization,
    create_branch,
    create_department,
    create_designation,
    create_employee,
    create_attendance,
)
from apps.attendance.models import Attendance

User = get_user_model()


class AttendancePermissionTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        # Organizations
        cls.organization = create_organization()
        cls.other_organization = create_organization(
            code="OTHER-ORG",
            name="Other Organization",
        )

        # Organization structures
        cls.branch = create_branch(cls.organization)
        cls.department = create_department(cls.organization)
        cls.designation = create_designation(cls.organization)

        cls.other_branch = create_branch(cls.other_organization)
        cls.other_department = create_department(
            cls.other_organization
        )
        cls.other_designation = create_designation(
            cls.other_organization
        )

        # Employees
        cls.employee = create_employee(
            cls.organization,
            cls.branch,
            cls.department,
            cls.designation,
            employee_code="PERM001",
        )

        cls.manager_employee = create_employee(
            cls.organization,
            cls.branch,
            cls.department,
            cls.designation,
            employee_code="PERM002",
        )

        cls.direct_report = create_employee(
            cls.organization,
            cls.branch,
            cls.department,
            cls.designation,
            employee_code="PERM003",
        )

        cls.unrelated_employee = create_employee(
            cls.organization,
            cls.branch,
            cls.department,
            cls.designation,
            employee_code="PERM004",
        )

        cls.other_org_employee = create_employee(
            cls.other_organization,
            cls.other_branch,
            cls.other_department,
            cls.other_designation,
            employee_code="OTHER001",
        )

        # Manager relationship
        cls.direct_report.reporting_manager = cls.manager_employee
        cls.direct_report.save(
            update_fields=["reporting_manager"]
        )

        # Users
        cls.admin = cls.create_user(
            "admin",
            cls.organization,
            "ADMIN",
        )

        cls.hr_manager = cls.create_user(
            "hrmanager",
            cls.organization,
            "HR_MANAGER",
        )

        cls.manager = cls.create_user(
            "manager",
            cls.organization,
            "MANAGER",
        )

        cls.employee_user = cls.create_user(
            "employee",
            cls.organization,
            "EMPLOYEE",
        )

        cls.super_admin = cls.create_user(
            "superadmin",
            None,
            "SUPER_ADMIN",
        )

        # Link employee profiles to users
        cls.manager_employee.user = cls.manager
        cls.manager_employee.save(update_fields=["user"])

        cls.employee.user = cls.employee_user
        cls.employee.save(update_fields=["user"])

        # Attendance records
        cls.attendance_employee = create_attendance(
            cls.employee,
            date(2026, 5, 1),
        )

        cls.attendance_report = create_attendance(
            cls.direct_report,
            date(2026, 5, 1),
        )

        cls.attendance_unrelated = create_attendance(
            cls.unrelated_employee,
            date(2026, 5, 1),
        )

        cls.attendance_other_org = create_attendance(
            cls.other_org_employee,
            date(2026, 5, 1),
        )

        cls.attendance_manager = create_attendance(
            cls.manager_employee,
            date(2026, 5, 1),
        )

    @staticmethod
    def create_user(username, organization, role):
        return User.objects.create_user(
            username=username,
            email=f"{username}@test.com",
            password="TestPassword123!",
            organization=organization,
            role=role,
        )

    # --------------------------------------------------
    # Attendance queryset permissions
    # --------------------------------------------------

    def test_super_admin_can_view_all_organizations(self):
        queryset = get_attendance_queryset(self.super_admin)

        self.assertEqual(queryset.count(), 5)

    def test_admin_can_view_organization_attendance_only(self):
        queryset = get_attendance_queryset(self.admin)

        self.assertEqual(queryset.count(), 4)

        self.assertFalse(
            queryset.filter(
                employee=self.other_org_employee
            ).exists()
        )

    def test_hr_manager_can_view_organization_attendance(self):
        queryset = get_attendance_queryset(self.hr_manager)

        self.assertEqual(queryset.count(), 4)

    def test_manager_can_view_own_and_direct_report_attendance(self):
        manager_employee = self.manager_employee

        queryset = get_attendance_queryset(self.manager)

        employee_ids = set(
            queryset.values_list("employee_id", flat=True)
        )

        print("\nManager user ID:", self.manager.id)
        print("Manager employee ID:", manager_employee.id)
        print("Direct report ID:", self.direct_report.id)
        print("Direct report manager ID:", self.direct_report.reporting_manager_id)
        print("Returned employee IDs:", employee_ids)
        print("Manager attendance exists:",
              Attendance.objects.filter(
                  employee_id=self.manager_employee.id
              ).exists())

        print("Manager attendance count:",
              Attendance.objects.filter(
                  employee_id=self.manager_employee.id
              ).count())

        print("Manager attendance including deleted:",
              Attendance.all_objects.filter(
                  employee_id=self.manager_employee.id
              ).count())

        print("Manager organization:", self.manager.organization_id)
        print("Employee organization:", self.manager_employee.organization_id)

        print("Linked employee ID:",
              get_linked_employee(self.manager).id)

        self.assertEqual(
            employee_ids,
            {
                manager_employee.id,
                self.direct_report.id,
            },
        )



    def test_employee_can_view_own_attendance_only(self):
        queryset = get_attendance_queryset(self.employee_user)

        self.assertEqual(queryset.count(), 1)

        self.assertEqual(
            queryset.first().employee_id,
            self.employee.id,
        )

    # --------------------------------------------------
    # Manual attendance management permissions
    # --------------------------------------------------

    def test_admin_can_manage_employees_in_organization(self):
        self.assertTrue(
            can_manage_employee(
                self.admin,
                self.employee,
            )
        )

    def test_hr_manager_can_manage_employees_in_organization(self):
        self.assertTrue(
            can_manage_employee(
                self.hr_manager,
                self.employee,
            )
        )

    def test_manager_can_manage_direct_report(self):
        self.assertTrue(
            can_manage_employee(
                self.manager,
                self.direct_report,
            )
        )

    def test_manager_cannot_manage_own_attendance_manually(self):
        self.assertFalse(
            can_manage_employee(
                self.manager,
                self.manager_employee,
            )
        )

    def test_manager_cannot_manage_unrelated_employee(self):
        self.assertFalse(
            can_manage_employee(
                self.manager,
                self.unrelated_employee,
            )
        )

    def test_employee_cannot_manage_attendance_manually(self):
        self.assertFalse(
            can_manage_employee(
                self.employee_user,
                self.employee,
            )
        )

    def test_super_admin_can_manage_other_organization_employee(self):
        self.assertTrue(
            can_manage_employee(
                self.super_admin,
                self.other_org_employee,
            )
        )

    # --------------------------------------------------
    # Self-service check-in / check-out permissions
    # --------------------------------------------------

    def test_employee_can_perform_own_attendance(self):
        self.assertTrue(
            can_perform_self_attendance(
                self.employee_user,
                self.employee,
            )
        )

    def test_employee_cannot_perform_other_employee_attendance(self):
        self.assertFalse(
            can_perform_self_attendance(
                self.employee_user,
                self.unrelated_employee,
            )
        )

    def test_manager_can_perform_own_attendance(self):
        self.assertTrue(
            can_perform_self_attendance(
                self.manager,
                self.manager_employee,
            )
        )

    def test_manager_can_perform_direct_report_attendance(self):
        self.assertTrue(
            can_perform_self_attendance(
                self.manager,
                self.direct_report,
            )
        )

    def test_manager_cannot_perform_unrelated_employee_attendance(self):
        self.assertFalse(
            can_perform_self_attendance(
                self.manager,
                self.unrelated_employee,
            )
        )

    def test_admin_can_perform_organization_attendance(self):
        self.assertTrue(
            can_perform_self_attendance(
                self.admin,
                self.unrelated_employee,
            )
        )

    def test_hr_manager_can_perform_organization_attendance(self):
        self.assertTrue(
            can_perform_self_attendance(
                self.hr_manager,
                self.unrelated_employee,
            )
        )

    def test_admin_cannot_perform_other_organization_attendance(self):
        self.assertFalse(
            can_perform_self_attendance(
                self.admin,
                self.other_org_employee,
            )
        )

    def test_super_admin_can_perform_other_organization_attendance(self):
        self.assertTrue(
            can_perform_self_attendance(
                self.super_admin,
                self.other_org_employee,
            )
        )

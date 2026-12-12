
from datetime import date

from django.test import TestCase

from apps.reports.services import EmployeeReportService
from apps.employees.tests.factories import (
    create_organization,
    create_branch,
    create_department,
    create_designation,
    create_employee,
)
from apps.employees.models import Employee
from apps.departments.models import Department
from apps.designations.models import Designation
from apps.organization.models import Organization


class EmployeeReportServiceTests(TestCase):

    def setUp(self):
        self.organization = create_organization(
            code="ORG001",
            name="Organization One",
        )

        self.branch = create_branch(
            self.organization,
            code="BR001",
            name="Main Branch",
        )

        self.department = create_department(
            self.organization,
            code="DEP001",
            name="Engineering",
        )

        self.designation = create_designation(
            self.organization,
            code="DES001",
            name="Software Engineer",
        )

        self.employee1 = create_employee(
            organization=self.organization,
            branch=self.branch,
            department=self.department,
            designation=self.designation,
            employee_code="EMP001",
            first_name="Amit",
            joining_date=date(2026, 1, 10),
        )

        self.employee2 = create_employee(
            organization=self.organization,
            branch=self.branch,
            department=self.department,
            designation=self.designation,
            employee_code="EMP002",
            first_name="Rahul",
            joining_date=date(2026, 2, 15),
        )

        self.employee3 = create_employee(
            organization=self.organization,
            branch=self.branch,
            department=self.department,
            designation=self.designation,
            employee_code="EMP003",
            first_name="Neha",
            employment_status="INACTIVE",
            is_active=False,
            joining_date=date(2026, 3, 1),
        )

        self.other_organization = create_organization(
            code="ORG002",
            name="Organization Two",
        )

        self.other_branch = create_branch(
            self.other_organization,
            code="BR002",
        )

        self.other_department = create_department(
            self.other_organization,
            code="DEP002",
        )

        self.other_designation = create_designation(
            self.other_organization,
            code="DES002",
        )

        self.other_employee = create_employee(
            organization=self.other_organization,
            branch=self.other_branch,
            department=self.other_department,
            designation=self.other_designation,
            employee_code="EMP004",
        )

    def test_get_summary(self):
        result = EmployeeReportService.get_summary(
            organization=self.organization
        )

        self.assertEqual(result["total_employees"], 3)
        self.assertEqual(result["active_employees"], 2)
        self.assertEqual(result["inactive_employees"], 1)

    def test_get_summary_without_organization(self):
        result = EmployeeReportService.get_summary()

        self.assertEqual(result["total_employees"], 4)

    def test_department_wise_count(self):
        result = list(
            EmployeeReportService.get_department_wise_count(
                organization=self.organization
            )
        )

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["department__name"], "Engineering")
        self.assertEqual(result[0]["employee_count"], 3)

    def test_designation_wise_count(self):
        result = list(
            EmployeeReportService.get_designation_wise_count(
                organization=self.organization
            )
        )

        self.assertEqual(len(result), 1)
        self.assertEqual(
            result[0]["designation__name"],
            "Software Engineer",
        )
        self.assertEqual(result[0]["employee_count"], 3)

    def test_employment_status_count(self):
        result = list(
            EmployeeReportService.get_employment_status_count(
                organization=self.organization
            )
        )

        status_counts = {
            item["employment_status"]: item["employee_count"]
            for item in result
        }

        self.assertEqual(status_counts["ACTIVE"], 2)
        self.assertEqual(status_counts["INACTIVE"], 1)

    def test_new_joiners_within_date_range(self):
        result = EmployeeReportService.get_new_joiners(
            organization=self.organization,
            start_date=date(2026, 2, 1),
            end_date=date(2026, 3, 31),
        )

        employee_codes = list(
            result.values_list("employee_code", flat=True)
        )

        self.assertEqual(employee_codes, ["EMP003", "EMP002"])

    def test_new_joiners_excludes_employees_outside_date_range(self):
        result = EmployeeReportService.get_new_joiners(
            organization=self.organization,
            start_date=date(2026, 2, 1),
            end_date=date(2026, 2, 28),
        )

        self.assertEqual(result.count(), 1)
        self.assertEqual(
            result.first().employee_code,
            "EMP002",
        )

    def test_directory_department_filter(self):
        result = EmployeeReportService.get_employee_directory(
            organization=self.organization,
            department_id=self.department.uuid,
        )

        self.assertEqual(result.count(), 3)

    def test_directory_branch_filter(self):
        result = EmployeeReportService.get_employee_directory(
            organization=self.organization,
            branch_id=self.branch.uuid,
        )

        self.assertEqual(result.count(), 3)

    def test_directory_designation_filter(self):
        result = EmployeeReportService.get_employee_directory(
            organization=self.organization,
            designation_id=self.designation.uuid,
        )

        self.assertEqual(result.count(), 3)

    def test_directory_employment_status_filter(self):
        result = EmployeeReportService.get_employee_directory(
            organization=self.organization,
            employment_status="INACTIVE",
        )

        self.assertEqual(result.count(), 1)
        self.assertEqual(
            result.first().employee_code,
            "EMP003",
        )

    def test_directory_employment_type_filter(self):
        result = EmployeeReportService.get_employee_directory(
            organization=self.organization,
            employment_type="FULL TIME",
        )

        self.assertEqual(result.count(), 3)

    def test_directory_joining_date_filter(self):
        result = EmployeeReportService.get_employee_directory(
            organization=self.organization,
            joining_date_from=date(2026, 2, 1),
            joining_date_to=date(2026, 2, 28),
        )

        self.assertEqual(result.count(), 1)
        self.assertEqual(
            result.first().employee_code,
            "EMP002",
        )

    def test_directory_search(self):
        result = EmployeeReportService.get_employee_directory(
            organization=self.organization,
            search="Amit",
        )

        self.assertEqual(result.count(), 1)
        self.assertEqual(
            result.first().employee_code,
            "EMP001",
        )

    def test_directory_search_by_employee_code(self):
        result = EmployeeReportService.get_employee_directory(
            organization=self.organization,
            search="EMP002",
        )

        self.assertEqual(result.count(), 1)

    def test_directory_organization_isolation(self):
        result = EmployeeReportService.get_employee_directory(
            organization=self.organization
        )

        employee_codes = list(
            result.values_list("employee_code", flat=True)
        )

        self.assertNotIn("EMP004", employee_codes)
        self.assertEqual(result.count(), 3)

    def test_soft_deleted_employees_are_excluded(self):
        self.employee1.delete()

        result = EmployeeReportService.get_employee_directory(
            organization=self.organization
        )

        employee_codes = list(
            result.values_list("employee_code", flat=True)
        )

        self.assertNotIn("EMP001", employee_codes)
        self.assertEqual(result.count(), 2)

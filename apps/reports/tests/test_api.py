
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.employees.tests.factories import (
    create_organization,
    create_branch,
    create_department,
    create_designation,
    create_employee,
)


class EmployeeReportAPITests(APITestCase):

    def setUp(self):
        # Organization 1
        self.organization = create_organization(
            code="REPORT-ORG-1",
            name="Report Organization One",
        )

        self.branch = create_branch(
            organization=self.organization,
            code="REPORT-BR-1",
        )

        self.department = create_department(
            organization=self.organization,
            code="REPORT-DEP-1",
            name="Engineering",
        )

        self.designation = create_designation(
            organization=self.organization,
            code="REPORT-DES-1",
            name="Software Engineer",
        )

        # Organization 2
        self.organization2 = create_organization(
            code="REPORT-ORG-2",
            name="Report Organization Two",
        )

        self.branch2 = create_branch(
            organization=self.organization2,
            code="REPORT-BR-2",
        )

        self.department2 = create_department(
            organization=self.organization2,
            code="REPORT-DEP-2",
            name="Finance",
        )

        self.designation2 = create_designation(
            organization=self.organization2,
            code="REPORT-DES-2",
            name="Accountant",
        )

        # Employees
        self.employee1 = create_employee(
            organization=self.organization,
            branch=self.branch,
            department=self.department,
            designation=self.designation,
            employee_code="RPT001",
            first_name="Amit",
            joining_date="2026-01-10",
        )

        self.employee2 = create_employee(
            organization=self.organization,
            branch=self.branch,
            department=self.department,
            designation=self.designation,
            employee_code="RPT002",
            first_name="Rahul",
            joining_date="2026-03-15",
        )

        self.employee3 = create_employee(
            organization=self.organization2,
            branch=self.branch2,
            department=self.department2,
            designation=self.designation2,
            employee_code="RPT003",
            first_name="Neha",
            joining_date="2026-02-10",
        )

        # Users
        self.admin = User.objects.create_user(
            username="reports_admin",
            email="reports_admin@example.com",
            password="TestPassword123!",
            role="ADMIN",
            organization=self.organization,
        )

        self.hr_manager = User.objects.create_user(
            username="reports_hr",
            email="reports_hr@example.com",
            password="TestPassword123!",
            role="HR_MANAGER",
            organization=self.organization,
        )

        self.super_admin = User.objects.create_user(
            username="reports_super_admin",
            email="reports_super_admin@example.com",
            password="TestPassword123!",
            role="SUPER_ADMIN",
            organization=None,
        )

        self.manager = User.objects.create_user(
            username="reports_manager",
            email="reports_manager@example.com",
            password="TestPassword123!",
            role="MANAGER",
            organization=self.organization,
        )

        self.employee_user = User.objects.create_user(
            username="reports_employee",
            email="reports_employee@example.com",
            password="TestPassword123!",
            role="EMPLOYEE",
            organization=self.organization,
        )

        self.summary_url = "/api/reports/employees/summary/"
        self.directory_url = "/api/reports/employees/directory/"
        self.department_url = "/api/reports/employees/departments/"
        self.designation_url = "/api/reports/employees/designations/"
        self.status_url = "/api/reports/employees/employment-status/"
        self.new_joiners_url = "/api/reports/employees/new-joiners/"

        self.all_urls = [
            self.summary_url,
            self.directory_url,
            self.department_url,
            self.designation_url,
            self.status_url,
            (
                self.new_joiners_url
                + "?start_date=2026-01-01&end_date=2026-12-31"
            ),
        ]

        self.client.force_authenticate(user=self.admin)

    def test_summary_report(self):
        response = self.client.get(self.summary_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertTrue(response.data["success"])

        self.assertEqual(
            response.data["data"]["total_employees"],
            2,
        )

    def test_directory_report(self):
        response = self.client.get(self.directory_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertTrue(response.data["success"])

        items = response.data["data"]["items"]

        self.assertEqual(len(items), 2)

    def test_directory_report_pagination(self):
        response = self.client.get(
            f"{self.directory_url}?page=1&page_size=1"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        pagination = response.data["data"]["pagination"]

        self.assertEqual(pagination["page"], 1)
        self.assertEqual(pagination["page_size"], 1)
        self.assertEqual(pagination["total_items"], 2)
        self.assertEqual(pagination["total_pages"], 2)
        self.assertTrue(pagination["has_next"])

    def test_department_wise_report(self):
        response = self.client.get(self.department_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertTrue(response.data["success"])
        self.assertEqual(len(response.data["data"]), 1)

        self.assertEqual(
            response.data["data"][0]["employee_count"],
            2,
        )

    def test_designation_wise_report(self):
        response = self.client.get(self.designation_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertTrue(response.data["success"])
        self.assertEqual(len(response.data["data"]), 1)

        self.assertEqual(
            response.data["data"][0]["employee_count"],
            2,
        )

    def test_employment_status_report(self):
        response = self.client.get(self.status_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertTrue(response.data["success"])

    def test_new_joiner_report(self):
        response = self.client.get(
            self.new_joiners_url,
            {
                "start_date": "2026-02-01",
                "end_date": "2026-03-31",
            },
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        items = response.data["data"]["items"]

        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["employee_code"], "RPT002")

    def test_invalid_new_joiner_date_range(self):
        response = self.client.get(
            self.new_joiners_url,
            {
                "start_date": "2026-12-31",
                "end_date": "2026-01-01",
            },
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertFalse(response.data["success"])

    def test_admin_cannot_access_another_organization(self):
        response = self.client.get(
            f"{self.summary_url}?organization={self.organization2.uuid}"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["data"]["total_employees"],
            2,
        )

    def test_hr_manager_can_access_own_organization(self):
        self.client.force_authenticate(user=self.hr_manager)

        response = self.client.get(self.summary_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["data"]["total_employees"],
            2,
        )

    def test_super_admin_can_access_all_organizations(self):
        self.client.force_authenticate(user=self.super_admin)

        response = self.client.get(self.summary_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["data"]["total_employees"],
            3,
        )

    def test_super_admin_can_filter_organization(self):
        self.client.force_authenticate(user=self.super_admin)

        response = self.client.get(
            f"{self.summary_url}?organization={self.organization2.uuid}"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["data"]["total_employees"],
            1,
        )

    def test_manager_cannot_access_reports(self):
        self.client.force_authenticate(user=self.manager)

        for url in self.all_urls:
            with self.subTest(url=url):
                response = self.client.get(url)

                self.assertEqual(
                    response.status_code,
                    status.HTTP_403_FORBIDDEN,
                )

    def test_employee_cannot_access_reports(self):
        self.client.force_authenticate(user=self.employee_user)

        for url in self.all_urls:
            with self.subTest(url=url):
                response = self.client.get(url)

                self.assertEqual(
                    response.status_code,
                    status.HTTP_403_FORBIDDEN,
                )

    def test_unauthenticated_user_cannot_access_reports(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(self.summary_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_admin_without_organization_is_forbidden(self):
        admin_without_org = User.objects.create_user(
            username="reports_admin_no_org",
            email="reports_admin_no_org@example.com",
            password="TestPassword123!",
            role="ADMIN",
            organization=None,
        )

        self.client.force_authenticate(user=admin_without_org)

        response = self.client.get(self.summary_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_super_admin_invalid_organization_uuid(self):
        self.client.force_authenticate(user=self.super_admin)

        response = self.client.get(
            f"{self.summary_url}?organization=invalid-uuid"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_directory_uuid_department_filter(self):
        response = self.client.get(
            self.directory_url,
            {"department": str(self.department.uuid)},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        items = response.data["data"]["items"]

        self.assertEqual(len(items), 2)

    def test_deleted_employee_not_in_directory(self):
        self.employee1.delete()

        response = self.client.get(self.directory_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        items = response.data["data"]["items"]

        employee_codes = [
            item["employee_code"]
            for item in items
        ]

        self.assertNotIn("RPT001", employee_codes)
        self.assertEqual(len(items), 1)

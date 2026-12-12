from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.attendance.tests.factories import (
    create_branch,
    create_department,
    create_designation,
    create_employee,
    create_organization,
)
from apps.payroll.models import PayrollPeriod, PayrollRecord, SalaryStructure
from apps.payroll.services import PayrollService


User = get_user_model()


class PayrollWorkflowAndSecurityTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org1 = create_organization(code="PW-ORG-1", name="Payroll Org 1")
        cls.org2 = create_organization(code="PW-ORG-2", name="Payroll Org 2")

        cls.branch1 = create_branch(cls.org1, code="PW-BR-1")
        cls.dept1 = create_department(cls.org1, code="PW-DEP-1")
        cls.desig1 = create_designation(cls.org1, code="PW-DES-1")

        cls.branch2 = create_branch(cls.org2, code="PW-BR-2")
        cls.dept2 = create_department(cls.org2, code="PW-DEP-2")
        cls.desig2 = create_designation(cls.org2, code="PW-DES-2")

        cls.hr_user = User.objects.create_user(
            username="pw_hr",
            email="pw_hr@example.com",
            password="TestPassword123!",
            role="HR_MANAGER",
            organization=cls.org1,
        )
        cls.admin_user = User.objects.create_user(
            username="pw_admin",
            email="pw_admin@example.com",
            password="TestPassword123!",
            role="ADMIN",
            organization=cls.org1,
        )
        cls.mgr_user = User.objects.create_user(
            username="pw_mgr",
            email="pw_mgr@example.com",
            password="TestPassword123!",
            role="MANAGER",
            organization=cls.org1,
        )
        cls.emp_user = User.objects.create_user(
            username="pw_emp",
            email="pw_emp@example.com",
            password="TestPassword123!",
            role="EMPLOYEE",
            organization=cls.org1,
        )

        cls.mgr_emp = create_employee(
            cls.org1,
            cls.branch1,
            cls.dept1,
            cls.desig1,
            employee_code="PWMGR1",
            user=cls.mgr_user,
        )
        cls.emp1 = create_employee(
            cls.org1,
            cls.branch1,
            cls.dept1,
            cls.desig1,
            employee_code="PWEMP1",
            reporting_manager=cls.mgr_emp,
            user=cls.emp_user,
        )
        cls.deleted_emp = create_employee(
            cls.org1,
            cls.branch1,
            cls.dept1,
            cls.desig1,
            employee_code="PWDEL1",
        )
        cls.other_emp = create_employee(
            cls.org2,
            cls.branch2,
            cls.dept2,
            cls.desig2,
            employee_code="PWOTH1",
        )

    def test_uuid_workflow_and_active_structure_monetary_protection(self):
        self.client.force_authenticate(user=self.hr_user)

        # Create salary structure with UUID workflow
        create_res = self.client.post(
            reverse("salary-structure-list-create"),
            {
                "name": "Engineering L1",
                "currency": "INR",
                "basic_salary": "31000.00",
                "hra": "9000.00",
                "other_allowances": "2000.00",
                "other_deductions": "1000.00",
            },
            format="json",
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        struct_uuid = create_res.data["data"]["uuid"]

        # Assign using UUIDs
        assign_res = self.client.post(
            reverse("employee-salary-list-create"),
            {
                "employee": str(self.emp1.uuid),
                "salary_structure": struct_uuid,
                "effective_from": "2026-04-16",  # Mid-month joiner!
            },
            format="json",
        )
        self.assertEqual(assign_res.status_code, status.HTTP_201_CREATED)

        # Monetary edit on active salary structure must be blocked
        patch_res = self.client.patch(
            reverse("salary-structure-detail", kwargs={"uuid": struct_uuid}),
            {"basic_salary": "99999.00"},
            format="json",
        )
        self.assertEqual(patch_res.status_code, status.HTTP_400_BAD_REQUEST)

        # Name-only edit is still permitted
        name_patch = self.client.patch(
            reverse("salary-structure-detail", kwargs={"uuid": struct_uuid}),
            {"name": "Engineering Level 1"},
            format="json",
        )
        self.assertEqual(name_patch.status_code, status.HTTP_200_OK)

        # Create period & calculate: mid-month April 16..30 = 15/30 days = 0.5
        period_res = self.client.post(
            reverse("payroll-period-list-create"),
            {"month": 4, "year": 2026},
            format="json",
        )
        self.assertEqual(period_res.status_code, status.HTTP_201_CREATED)
        period_uuid = period_res.data["data"]["uuid"]

        calc_res = self.client.post(
            reverse("payroll-period-calculate", kwargs={"uuid": period_uuid})
        )
        self.assertEqual(calc_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(calc_res.data["data"]), 1)
        self.assertEqual(
            Decimal(calc_res.data["data"][0]["gross_salary"]),
            Decimal("21000.00"),
        )
        self.assertEqual(
            Decimal(calc_res.data["data"][0]["net_salary"]),
            Decimal("20500.00"),
        )

        # Recalculate while PENDING_APPROVAL works
        recalc_res = self.client.post(
            reverse("payroll-period-recalculate", kwargs={"uuid": period_uuid})
        )
        self.assertEqual(recalc_res.status_code, status.HTTP_200_OK)

        # Approve and mark paid
        approve_res = self.client.post(
            reverse("payroll-period-approve", kwargs={"uuid": period_uuid})
        )
        self.assertEqual(approve_res.status_code, status.HTTP_200_OK)

        # Cannot recalculate or cancel once approved
        self.assertEqual(
            self.client.post(
                reverse("payroll-period-recalculate", kwargs={"uuid": period_uuid})
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            self.client.post(
                reverse("payroll-period-cancel", kwargs={"uuid": period_uuid})
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        paid_res = self.client.post(
            reverse("payroll-period-mark-paid", kwargs={"uuid": period_uuid})
        )
        self.assertEqual(paid_res.status_code, status.HTTP_200_OK)

        # Generate payslip & download PDF using the recalculated record UUID
        record_uuid = recalc_res.data["data"][0]["uuid"]
        slip_res = self.client.post(
            reverse("payroll-generate-payslip", kwargs={"uuid": record_uuid})
        )
        self.assertEqual(slip_res.status_code, status.HTTP_201_CREATED)
        slip_uuid = slip_res.data["data"]["uuid"]

        pdf_res = self.client.get(
            reverse("payroll-payslip-download", kwargs={"uuid": slip_uuid})
        )
        self.assertEqual(pdf_res.status_code, status.HTTP_200_OK)
        self.assertEqual(pdf_res["Content-Type"], "application/pdf")
        self.assertTrue(pdf_res.content.startswith(b"%PDF-"))

    def test_soft_deleted_employee_excluded_from_payroll(self):
        structure = SalaryStructure.objects.create(
            organization=self.org1,
            name="Deleted Test Struct",
            currency="INR",
            basic_salary=Decimal("20000.00"),
        )
        PayrollService.assign_salary(
            employee=self.deleted_emp,
            salary_structure=structure,
            effective_from=date(2026, 1, 1),
        )
        PayrollService.assign_salary(
            employee=self.emp1,
            salary_structure=structure,
            effective_from=date(2026, 1, 1),
        )
        self.deleted_emp.delete()

        period = PayrollService.create_payroll_period(
            organization=self.org1, month=5, year=2026
        )
        records = PayrollService.calculate_payroll(
            payroll_period=period, processed_by=self.hr_user
        )
        self.assertEqual(records.count(), 1)
        self.assertEqual(records.first().employee_id, self.emp1.id)

    def test_manager_cannot_view_periods_or_subordinate_payroll(self):
        structure = SalaryStructure.objects.create(
            organization=self.org1,
            name="Mgr Scope Struct",
            currency="INR",
            basic_salary=Decimal("25000.00"),
        )
        PayrollService.assign_salary(
            employee=self.emp1,
            salary_structure=structure,
            effective_from=date(2026, 1, 1),
        )
        period = PayrollService.create_payroll_period(
            organization=self.org1, month=6, year=2026
        )
        records = PayrollService.calculate_payroll(
            payroll_period=period, processed_by=self.hr_user
        )
        PayrollService.approve_payroll(
            payroll_period=period, approved_by=self.admin_user
        )
        payslip = PayrollService.generate_payslip(payroll_record=records.first())

        self.client.force_authenticate(user=self.mgr_user)
        # Manager cannot list org-wide payroll periods
        self.assertEqual(
            self.client.get(reverse("payroll-period-list-create")).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        # Manager cannot see subordinate's record or download subordinate's payslip
        rec_res = self.client.get(reverse("payroll-record-list"))
        self.assertEqual(rec_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(rec_res.data["data"]["items"]), 0)

        self.assertEqual(
            self.client.get(
                reverse("payroll-payslip-download", kwargs={"uuid": payslip.uuid})
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_invalid_query_params_return_400_instead_of_500(self):
        self.client.force_authenticate(user=self.hr_user)
        self.assertEqual(
            self.client.get(
                reverse("payroll-period-list-create") + "?month=abc"
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            self.client.get(
                reverse("payroll-record-list") + "?employee=bad-uuid"
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            self.client.get(
                reverse("salary-structure-list-create") + "?is_active=maybe"
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_cancel_draft_payroll_period(self):
        self.client.force_authenticate(user=self.hr_user)
        period = PayrollService.create_payroll_period(
            organization=self.org1, month=7, year=2026
        )
        res = self.client.post(
            reverse("payroll-period-cancel", kwargs={"uuid": period.uuid})
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        period.refresh_from_db()
        self.assertEqual(period.status, PayrollPeriod.Status.CANCELLED)

from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.auditlogs.services import AuditService
from apps.organization.models import Organization


class AuditLogAPITests(APITestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Audit Org", code="AUDORG")
        self.other_org = Organization.objects.create(name="Other Audit Org", code="OTHAUD")
        self.admin = User.objects.create_user(
            username="audit_admin",
            email="audit_admin@example.com",
            password="Password123!",
            role=User.Role.ADMIN,
            organization=self.org,
        )
        self.hr = User.objects.create_user(
            username="audit_hr",
            email="audit_hr@example.com",
            password="Password123!",
            role=User.Role.HR_MANAGER,
            organization=self.org,
        )
        AuditService.log(
            action="PAYROLL_APPROVED",
            resource_type="PayrollRecord",
            resource_uuid="11111111-1111-1111-1111-111111111111",
            actor=self.admin,
            organization=self.org,
            details={"month": 3, "year": 2026},
        )
        AuditService.log(
            action="PAYROLL_APPROVED",
            resource_type="PayrollRecord",
            resource_uuid="22222222-2222-2222-2222-222222222222",
            actor=None,
            organization=self.other_org,
        )

    def test_admin_sees_own_org_audit_logs_and_hr_forbidden(self):
        self.client.force_authenticate(user=self.hr)
        self.assertEqual(
            self.client.get("/api/audit-logs/").status_code,
            status.HTTP_403_FORBIDDEN,
        )

        self.client.force_authenticate(user=self.admin)
        resp = self.client.get("/api/audit-logs/?action=PAYROLL_APPROVED")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        items = resp.data["data"]["items"]
        self.assertEqual(len(items), 1)
        self.assertEqual(
            items[0]["resource_uuid"],
            "11111111-1111-1111-1111-111111111111",
        )

import os
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.organization.models import Organization


class AccountsAuthAndUserManagementTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org1 = Organization.objects.create(name="Org One", code="ACC-ORG1")
        cls.org2 = Organization.objects.create(name="Org Two", code="ACC-ORG2")

        cls.super_admin = User.objects.create_user(
            username="acc_sa",
            email="acc_sa@example.com",
            password="OldPassword@123",
            role=User.Role.SUPER_ADMIN,
        )
        cls.admin1 = User.objects.create_user(
            username="acc_admin1",
            email="acc_admin1@example.com",
            password="OldPassword@123",
            role=User.Role.ADMIN,
            organization=cls.org1,
        )
        cls.admin2 = User.objects.create_user(
            username="acc_admin2",
            email="acc_admin2@example.com",
            password="OldPassword@123",
            role=User.Role.ADMIN,
            organization=cls.org2,
        )
        cls.emp1 = User.objects.create_user(
            username="acc_emp1",
            email="acc_emp1@example.com",
            password="OldPassword@123",
            role=User.Role.EMPLOYEE,
            organization=cls.org1,
        )

    def test_csrf_login_me_refresh_and_logout_flow(self):
        csrf_res = self.client.get(reverse("accounts:csrf"))
        self.assertEqual(csrf_res.status_code, status.HTTP_200_OK)
        self.assertIn("csrfToken", csrf_res.data)

        login_res = self.client.post(
            reverse("accounts:login"),
            {"username": "acc_emp1@example.com", "password": "OldPassword@123"},
            format="json",
        )
        self.assertEqual(login_res.status_code, status.HTTP_200_OK)
        self.assertIn("access_token", login_res.cookies)
        self.assertIn("refresh_token", login_res.cookies)

        me_res = self.client.get(reverse("accounts:me"))
        self.assertEqual(me_res.status_code, status.HTTP_200_OK)
        self.assertEqual(
            me_res.data["data"]["organization_uuid"],
            str(self.org1.uuid),
        )
        self.assertEqual(me_res.data["data"]["organization_name"], "Org One")

        refresh_res = self.client.post(reverse("accounts:refresh"))
        self.assertEqual(refresh_res.status_code, status.HTTP_200_OK)

        logout_res = self.client.post(reverse("accounts:logout"))
        self.assertEqual(logout_res.status_code, status.HTTP_200_OK)

    def test_csrf_enforced_on_cookie_logout_when_csrf_checks_enabled(self):
        csrf_client = APIClient(enforce_csrf_checks=True)
        res = csrf_client.post(reverse("accounts:logout"))
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    def test_change_password_workflow(self):
        self.client.force_authenticate(user=self.emp1)
        bad_res = self.client.post(
            reverse("accounts:change-password"),
            {
                "current_password": "WrongPassword!",
                "new_password": "NewStrongPassword@999",
                "confirm_password": "NewStrongPassword@999",
            },
            format="json",
        )
        self.assertEqual(bad_res.status_code, status.HTTP_400_BAD_REQUEST)

        ok_res = self.client.post(
            reverse("accounts:change-password"),
            {
                "current_password": "OldPassword@123",
                "new_password": "NewStrongPassword@999",
                "confirm_password": "NewStrongPassword@999",
            },
            format="json",
        )
        self.assertEqual(ok_res.status_code, status.HTTP_200_OK)
        self.emp1.refresh_from_db()
        self.assertTrue(self.emp1.check_password("NewStrongPassword@999"))

    def test_user_management_rbac_and_org_isolation(self):
        self.client.force_authenticate(user=self.emp1)
        self.assertEqual(
            self.client.get(reverse("accounts:user-list-create")).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        self.client.force_authenticate(user=self.admin1)
        list_res = self.client.get(reverse("accounts:user-list-create"))
        self.assertEqual(list_res.status_code, status.HTTP_200_OK)
        emails = [u["email"] for u in list_res.data["data"]["items"]]
        self.assertIn("acc_emp1@example.com", emails)
        self.assertNotIn("acc_admin2@example.com", emails)
        self.assertNotIn("acc_sa@example.com", emails)

        # Admin cannot create SUPER_ADMIN
        sa_create = self.client.post(
            reverse("accounts:user-list-create"),
            {
                "username": "bad_sa",
                "email": "bad_sa@example.com",
                "password": "StrongPassword@123",
                "role": User.Role.SUPER_ADMIN,
            },
            format="json",
        )
        self.assertEqual(sa_create.status_code, status.HTTP_403_FORBIDDEN)

        # Admin cannot view other org's admin
        other_res = self.client.get(
            reverse("accounts:user-detail", kwargs={"uuid": self.admin2.uuid})
        )
        self.assertEqual(other_res.status_code, status.HTTP_404_NOT_FOUND)

        # Admin can create a regular employee user in their own org
        create_res = self.client.post(
            reverse("accounts:user-list-create"),
            {
                "username": "new_org1_user",
                "email": "new_org1_user@example.com",
                "password": "StrongPassword@123",
                "role": User.Role.EMPLOYEE,
            },
            format="json",
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(
            create_res.data["data"]["organization_uuid"], str(self.org1.uuid)
        )

    def test_createsuperuser_works_with_email_only(self):
        with patch.dict(os.environ, {"DJANGO_SUPERUSER_PASSWORD": "SuperPassword@123"}):
            out = StringIO()
            call_command(
                "createsuperuser",
                interactive=False,
                email="cli_superuser@example.com",
                stdout=out,
            )

        created = User.objects.get(email="cli_superuser@example.com")
        self.assertTrue(created.is_superuser)
        self.assertTrue(created.is_staff)
        self.assertEqual(created.role, User.Role.SUPER_ADMIN)
        self.assertTrue(created.username.startswith("cli_superuser"))
        self.assertTrue(created.check_password("SuperPassword@123"))

    def test_seed_role_users_creates_all_five_roles(self):
        out = StringIO()
        call_command(
            "seed_role_users",
            org_code="ACC-ORG1",
            password="SeedPassword@123",
            stdout=out,
        )
        for role in (
            User.Role.SUPER_ADMIN,
            User.Role.ADMIN,
            User.Role.HR_MANAGER,
            User.Role.MANAGER,
            User.Role.EMPLOYEE,
        ):
            self.assertTrue(User.objects.filter(role=role).exists())

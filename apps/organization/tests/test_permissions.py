from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.organization.models import Branch, Organization

from .factories import create_branch, create_organization, create_user


class OrganizationAndBranchMultiTenancyTests(APITestCase):
    def setUp(self):
        self.org1 = create_organization(name="Org One", code="MT-ORG1")
        self.org2 = create_organization(name="Org Two", code="MT-ORG2")
        self.branch1 = create_branch(self.org1, name="Branch 1", code="MT-BR1")
        self.branch2 = create_branch(self.org2, name="Branch 2", code="MT-BR2")

        self.admin1 = create_user(
            email="mt_admin1@test.com",
            role=User.Role.ADMIN,
            organization=self.org1,
        )
        self.hr1 = create_user(
            email="mt_hr1@test.com",
            role=User.Role.HR_MANAGER,
            organization=self.org1,
        )
        self.super_admin = create_user(
            email="mt_sa@test.com",
            role=User.Role.SUPER_ADMIN,
            organization=None,
        )

    def test_admin_only_sees_own_organization_and_branches(self):
        self.client.force_authenticate(user=self.admin1)

        org_list = self.client.get("/api/v1/organizations/")
        self.assertEqual(org_list.status_code, status.HTTP_200_OK)
        uuids = [item["uuid"] for item in org_list.data["data"]["items"]]
        self.assertEqual(uuids, [str(self.org1.uuid)])

        self.assertEqual(
            self.client.get(f"/api/v1/organizations/{self.org2.uuid}/").status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            self.client.post(
                f"/api/v1/organizations/{self.org2.uuid}/deactivate/"
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )

        branch_list = self.client.get("/api/v1/organizations/branches/")
        b_uuids = [item["uuid"] for item in branch_list.data["data"]["items"]]
        self.assertEqual(b_uuids, [str(self.branch1.uuid)])

        self.assertEqual(
            self.client.get(
                f"/api/v1/organizations/branches/{self.branch2.uuid}/"
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            self.client.post(
                "/api/v1/organizations/branches/",
                {
                    "organization_uuid": str(self.org2.uuid),
                    "name": "Hack Branch",
                    "code": "HACK",
                },
                format="json",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_branch_delete_and_restore_and_recreate_code(self):
        self.client.force_authenticate(user=self.admin1)
        del_res = self.client.delete(
            f"/api/v1/organizations/branches/{self.branch1.uuid}/"
        )
        self.assertEqual(del_res.status_code, status.HTTP_200_OK)
        self.assertFalse(Branch.objects.filter(uuid=self.branch1.uuid).exists())

        res_res = self.client.post(
            f"/api/v1/organizations/branches/{self.branch1.uuid}/restore/"
        )
        self.assertEqual(res_res.status_code, status.HTTP_200_OK)
        self.assertTrue(Branch.objects.filter(uuid=self.branch1.uuid).exists())

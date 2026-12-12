from datetime import date
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.departments.models import Department
from apps.designations.models import Designation
from apps.documents.models import EmployeeDocument
from apps.employees.models import Employee
from apps.organization.models import Branch, Organization


class EmployeeDocumentAPITests(APITestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.temp_media = tempfile.mkdtemp()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.temp_media, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.org = Organization.objects.create(name="Doc Org", code="DOCORG")
        self.other_org = Organization.objects.create(name="Other Org", code="OTHDOC")
        self.branch = Branch.objects.create(organization=self.org, name="HQ", code="HQ1")
        self.dept = Department.objects.create(organization=self.org, name="HR", code="HR1")
        self.desig = Designation.objects.create(
            organization=self.org, name="Exec", code="EXE", level=1
        )
        self.hr = User.objects.create_user(
            username="doc_hr",
            email="doc_hr@example.com",
            password="Password123!",
            role=User.Role.HR_MANAGER,
            organization=self.org,
        )
        self.emp_user = User.objects.create_user(
            username="doc_emp",
            email="doc_emp@example.com",
            password="Password123!",
            role=User.Role.EMPLOYEE,
            organization=self.org,
        )
        self.other_emp_user = User.objects.create_user(
            username="doc_other_emp",
            email="doc_other_emp@example.com",
            password="Password123!",
            role=User.Role.EMPLOYEE,
            organization=self.org,
        )
        self.emp = Employee.objects.create(
            user=self.emp_user,
            organization=self.org,
            branch=self.branch,
            department=self.dept,
            designation=self.desig,
            employee_code="DOC001",
            first_name="Jane",
            last_name="Doe",
            joining_date=date(2025, 1, 1),
            employment_type="FULL TIME",
        )
        self.other_org_emp = Employee.objects.create(
            organization=self.other_org,
            branch=Branch.objects.create(organization=self.other_org, name="OB", code="OB1"),
            department=Department.objects.create(organization=self.other_org, name="OD", code="OD1"),
            designation=Designation.objects.create(
                organization=self.other_org, name="ODe", code="ODE", level=1
            ),
            employee_code="XDOC001",
            first_name="Other",
            last_name="Org",
            joining_date=date(2025, 1, 1),
            employment_type="FULL TIME",
        )

    def test_upload_list_download_delete_and_isolation(self):
        with override_settings(MEDIA_ROOT=self.temp_media):
            self.client.force_authenticate(user=self.hr)
            upload_file = SimpleUploadedFile(
                "offer.pdf", b"%PDF-1.4 test offer letter", content_type="application/pdf"
            )
            upload_resp = self.client.post(
                "/api/documents/",
                {
                    "employee": str(self.emp.uuid),
                    "document_type": "OFFER_LETTER",
                    "title": "Offer Letter 2026",
                    "file": upload_file,
                },
                format="multipart",
            )
            self.assertEqual(upload_resp.status_code, status.HTTP_201_CREATED)
            doc_uuid = upload_resp.data["data"]["uuid"]

            bad_file = SimpleUploadedFile(
                "malware.exe", b"MZ...", content_type="application/octet-stream"
            )
            bad_resp = self.client.post(
                "/api/documents/",
                {
                    "employee": str(self.emp.uuid),
                    "document_type": "OTHER",
                    "title": "Bad File",
                    "file": bad_file,
                },
                format="multipart",
            )
            self.assertEqual(bad_resp.status_code, status.HTTP_400_BAD_REQUEST)

            cross_resp = self.client.post(
                "/api/documents/",
                {
                    "employee": str(self.other_org_emp.uuid),
                    "document_type": "ID_PROOF",
                    "title": "Cross",
                    "file": SimpleUploadedFile("id.png", b"PNG", content_type="image/png"),
                },
                format="multipart",
            )
            self.assertEqual(cross_resp.status_code, status.HTTP_403_FORBIDDEN)

            self.client.force_authenticate(user=self.emp_user)
            dl_resp = self.client.get(f"/api/documents/{doc_uuid}/download/")
            self.assertEqual(dl_resp.status_code, status.HTTP_200_OK)

            self.client.force_authenticate(user=self.other_emp_user)
            denied_resp = self.client.get(f"/api/documents/{doc_uuid}/")
            self.assertEqual(denied_resp.status_code, status.HTTP_404_NOT_FOUND)

            self.client.force_authenticate(user=self.hr)
            del_resp = self.client.delete(f"/api/documents/{doc_uuid}/")
            self.assertEqual(del_resp.status_code, status.HTTP_200_OK)
            self.assertFalse(EmployeeDocument.objects.filter(uuid=doc_uuid).exists())

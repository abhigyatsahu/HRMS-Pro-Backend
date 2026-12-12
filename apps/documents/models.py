import os
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from apps.core.models.soft_delete import SoftDeleteModel
from apps.core.models.timestamp import TimeStampedModel
from apps.employees.models import Employee
from apps.organization.models import Organization

ALLOWED_DOCUMENT_EXTENSIONS = {
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".txt",
}
MAX_DOCUMENT_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB


def validate_document_file(value):
    ext = os.path.splitext(getattr(value, "name", ""))[1].lower()
    if ext not in ALLOWED_DOCUMENT_EXTENSIONS:
        raise ValidationError(
            f"Unsupported file extension '{ext}'. Allowed: {', '.join(sorted(ALLOWED_DOCUMENT_EXTENSIONS))}."
        )
    if getattr(value, "size", 0) > MAX_DOCUMENT_SIZE_BYTES:
        raise ValidationError("Document file size cannot exceed 10 MB.")


class EmployeeDocument(SoftDeleteModel, TimeStampedModel):
    class DocumentType(models.TextChoices):
        ID_PROOF = "ID_PROOF", "ID Proof"
        RESUME = "RESUME", "Resume / CV"
        OFFER_LETTER = "OFFER_LETTER", "Offer Letter"
        CONTRACT = "CONTRACT", "Employment Contract"
        EXPERIENCE_LETTER = "EXPERIENCE_LETTER", "Experience Letter"
        EDUCATION = "EDUCATION", "Educational Certificate"
        TAX = "TAX", "Tax Document"
        OTHER = "OTHER", "Other"

    uuid = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )
    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="employee_documents",
    )
    employee = models.ForeignKey(
        Employee,
        on_delete=models.PROTECT,
        related_name="documents",
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="uploaded_documents",
    )
    document_type = models.CharField(
        max_length=30,
        choices=DocumentType.choices,
        default=DocumentType.OTHER,
        db_index=True,
    )
    title = models.CharField(max_length=200)
    file = models.FileField(
        upload_to="employees/documents/%Y/%m/",
        validators=[validate_document_file],
    )
    file_size = models.PositiveIntegerField(default=0)
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "employee_documents"
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["organization", "employee", "document_type"],
                name="doc_org_emp_type_idx",
            ),
        ]

    def __str__(self):
        return f"{self.employee.employee_code} - {self.title}"

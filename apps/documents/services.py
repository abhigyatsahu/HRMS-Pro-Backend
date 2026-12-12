from django.db import transaction

from apps.documents.models import EmployeeDocument


class DocumentService:
    @staticmethod
    @transaction.atomic
    def upload_document(*, employee, uploaded_by, document_type, title, file, notes=""):
        doc = EmployeeDocument(
            organization=employee.organization,
            employee=employee,
            uploaded_by=uploaded_by,
            document_type=document_type,
            title=title,
            file=file,
            file_size=getattr(file, "size", 0) or 0,
            notes=notes or "",
        )
        doc.full_clean()
        doc.save()
        return doc

    @staticmethod
    @transaction.atomic
    def update_document(*, document, validated_data):
        changed_fields = []
        for field in ("document_type", "title", "notes", "is_active"):
            if field in validated_data and getattr(document, field) != validated_data[field]:
                setattr(document, field, validated_data[field])
                changed_fields.append(field)
        if changed_fields:
            changed_fields.append("updated_at")
            document.save(update_fields=changed_fields)
        return document

    @staticmethod
    @transaction.atomic
    def delete_document(*, document):
        document.delete()
        return document

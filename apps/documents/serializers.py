from rest_framework import serializers

from apps.documents.models import EmployeeDocument, validate_document_file
from apps.employees.models import Employee


class EmployeeDocumentSerializer(serializers.ModelSerializer):
    employee_uuid = serializers.UUIDField(source="employee.uuid", read_only=True)
    employee_code = serializers.CharField(source="employee.employee_code", read_only=True)
    employee_name = serializers.CharField(source="employee.full_name", read_only=True)
    organization_uuid = serializers.UUIDField(source="organization.uuid", read_only=True)
    uploaded_by_email = serializers.EmailField(
        source="uploaded_by.email", read_only=True, allow_null=True
    )
    file_name = serializers.SerializerMethodField()

    class Meta:
        model = EmployeeDocument
        fields = [
            "uuid",
            "organization_uuid",
            "employee_uuid",
            "employee_code",
            "employee_name",
            "document_type",
            "title",
            "file_name",
            "file_size",
            "notes",
            "uploaded_by_email",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_file_name(self, obj) -> str:
        if not obj.file:
            return ""
        return obj.file.name.rsplit("/", 1)[-1]


class EmployeeDocumentCreateSerializer(serializers.Serializer):
    employee = serializers.SlugRelatedField(
        slug_field="uuid",
        queryset=Employee.objects.select_related("organization").all(),
    )
    document_type = serializers.ChoiceField(
        choices=EmployeeDocument.DocumentType.choices,
        default=EmployeeDocument.DocumentType.OTHER,
    )
    title = serializers.CharField(max_length=200)
    file = serializers.FileField(validators=[validate_document_file])
    notes = serializers.CharField(required=False, allow_blank=True, default="")

    def validate_title(self, value):
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Document title cannot be blank.")
        return cleaned


class EmployeeDocumentUpdateSerializer(serializers.Serializer):
    document_type = serializers.ChoiceField(
        choices=EmployeeDocument.DocumentType.choices,
        required=False,
    )
    title = serializers.CharField(max_length=200, required=False)
    notes = serializers.CharField(required=False, allow_blank=True)
    is_active = serializers.BooleanField(required=False)

    def validate_title(self, value):
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Document title cannot be blank.")
        return cleaned

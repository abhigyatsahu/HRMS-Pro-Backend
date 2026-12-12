from django.contrib import admin

from apps.documents.models import EmployeeDocument


@admin.register(EmployeeDocument)
class EmployeeDocumentAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "document_type",
        "employee",
        "organization",
        "file_size",
        "is_active",
        "is_deleted",
        "created_at",
    )
    list_filter = ("document_type", "is_active", "is_deleted", "organization")
    search_fields = ("title", "employee__employee_code", "employee__first_name")
    readonly_fields = ("uuid", "file_size", "created_at", "updated_at")

    def get_queryset(self, request):
        return EmployeeDocument.all_objects.select_related(
            "organization", "employee", "uploaded_by"
        ).all()

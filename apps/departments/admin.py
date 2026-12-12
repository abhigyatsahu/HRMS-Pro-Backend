from django.contrib import admin

from apps.departments.models import Department


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "code",
        "organization",
        "is_active",
        "is_deleted",
        "created_at",
    )
    list_filter = ("is_active", "is_deleted", "organization")
    search_fields = ("name", "code", "organization__name")
    readonly_fields = ("uuid", "created_at", "updated_at")
    ordering = ("organization__name", "name")

    def get_queryset(self, request):
        return Department.all_objects.select_related("organization").all()

from django.contrib import admin

from apps.employees.models import Employee


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    list_display = (
        "employee_code",
        "full_name",
        "organization",
        "department",
        "designation",
        "employment_status",
        "is_active",
        "is_deleted",
    )
    list_filter = (
        "is_active",
        "is_deleted",
        "employment_status",
        "employment_type",
        "organization",
    )
    search_fields = (
        "employee_code",
        "first_name",
        "last_name",
        "work_email",
        "personal_email",
    )
    readonly_fields = ("uuid", "created_at", "updated_at")
    ordering = ("organization__name", "employee_code")

    def get_queryset(self, request):
        return Employee.all_objects.select_related(
            "organization",
            "branch",
            "department",
            "designation",
            "user",
        ).all()

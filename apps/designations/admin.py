from django.contrib import admin

from apps.designations.models import Designation


@admin.register(Designation)
class DesignationAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "code",
        "level",
        "organization",
        "is_active",
        "is_deleted",
        "created_at",
    )
    list_filter = ("is_active", "is_deleted", "organization")
    search_fields = ("name", "code", "organization__name")
    readonly_fields = ("uuid", "created_at", "updated_at")
    ordering = ("organization__name", "level", "name")

    def get_queryset(self, request):
        return Designation.all_objects.select_related("organization").all()

from django.contrib import admin

from apps.attendance.models import (
    Attendance,
    DesignationShiftAssignment,
    EmployeeShiftAssignment,
    OrganizationAttendanceConfig,
    OrganizationHoliday,
    Shift,
)


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = (
        "employee",
        "attendance_date",
        "status",
        "check_in",
        "check_out",
        "is_late",
        "is_deleted",
    )
    list_filter = ("status", "is_late", "is_early_checkout", "is_deleted")
    search_fields = ("employee__employee_code", "employee__first_name", "employee__last_name")
    readonly_fields = ("uuid", "created_at", "updated_at")
    ordering = ("-attendance_date", "employee__employee_code")

    def get_queryset(self, request):
        return Attendance.all_objects.select_related("employee", "shift").all()


@admin.register(Shift)
class ShiftAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "organization", "start_time", "end_time", "is_active", "is_deleted")
    list_filter = ("is_active", "is_deleted", "organization")
    search_fields = ("name", "code", "organization__name")


@admin.register(OrganizationAttendanceConfig)
class OrganizationAttendanceConfigAdmin(admin.ModelAdmin):
    list_display = ("organization", "timezone", "default_shift", "is_active", "is_deleted")
    list_filter = ("is_active", "is_deleted")


@admin.register(OrganizationHoliday)
class OrganizationHolidayAdmin(admin.ModelAdmin):
    list_display = ("name", "holiday_date", "organization", "is_active", "is_deleted")
    list_filter = ("is_active", "is_deleted", "organization")
    search_fields = ("name", "organization__name")


@admin.register(DesignationShiftAssignment)
class DesignationShiftAssignmentAdmin(admin.ModelAdmin):
    list_display = ("designation", "shift", "effective_from", "effective_to", "is_active")
    list_filter = ("is_active", "is_deleted", "organization")


@admin.register(EmployeeShiftAssignment)
class EmployeeShiftAssignmentAdmin(admin.ModelAdmin):
    list_display = ("employee", "shift", "effective_from", "effective_to", "is_active")
    list_filter = ("is_active", "is_deleted")

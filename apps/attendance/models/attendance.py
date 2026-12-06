import uuid

from django.db import models

from apps.attendance.managers.attendance import AttendanceManager
from apps.attendance.querysets.attendance import AttendanceQuerySet
from apps.common.choices.attendance import AttendanceStatusChoices
from apps.core.models.soft_delete import SoftDeleteModel
from apps.employees.models import Employee


class Attendance(SoftDeleteModel):
    uuid = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )

    employee = models.ForeignKey(
        Employee,
        on_delete=models.PROTECT,
        related_name="attendance_records",
    )

    attendance_date = models.DateField(
        db_index=True,
    )

    shift = models.ForeignKey(
        "attendance.Shift",
        on_delete=models.PROTECT,
        related_name="attendance_records",
        null=True,
        blank=True,
    )

    scheduled_start = models.DateTimeField(
        null=True,
        blank=True,
    )

    scheduled_end = models.DateTimeField(
        null=True,
        blank=True,
    )

    check_in = models.DateTimeField(
        null=True,
        blank=True,
    )

    check_out = models.DateTimeField(
        null=True,
        blank=True,
    )

    status = models.CharField(
        max_length=30,
        choices=AttendanceStatusChoices.choices,
        default=AttendanceStatusChoices.PRESENT,
        db_index=True,
    )

    work_duration = models.DurationField(
        null=True,
        blank=True,
    )

    is_late = models.BooleanField(
        default=False,
        db_index=True,
    )

    is_early_checkout = models.BooleanField(
        default=False,
        db_index=True,
    )

    remarks = models.TextField(
        blank=True,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    objects = AttendanceManager()

    all_objects = models.Manager.from_queryset(AttendanceQuerySet)()

    class Meta:
        app_label = "attendance"
        db_table = "attendance"
        ordering = ["-attendance_date", "employee__employee_code"]

        constraints = [
            models.UniqueConstraint(
                fields=["employee", "attendance_date"],
                condition=models.Q(is_deleted=False),
                name="unique_active_employee_attendance_date",
            ),
        ]

        indexes = [
            models.Index(
                fields=["employee", "attendance_date"],
                name="attendance_emp_date_idx",
            ),
            models.Index(
                fields=["attendance_date", "status"],
                name="attendance_date_status_idx",
            ),
            models.Index(
                fields=["status"],
                name="attendance_status_idx",
            ),
            models.Index(
                fields=["is_late"],
                name="attendance_late_idx",
            ),
        ]

    def __str__(self):
        return (
            f"{self.employee.employee_code} - "
            f"{self.attendance_date} - "
            f"{self.status}"
        )
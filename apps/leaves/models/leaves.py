import uuid
from django.utils import timezone

from django.db import models
from django.core.exceptions import ValidationError

from apps.common.choices.leave import (
    LeaveStatusChoices,
    LeaveTypeChoices,
)
from apps.core.models.soft_delete import SoftDeleteModel
from apps.employees.models import Employee
from apps.leaves.managers.leaves import LeaveManager
from apps.leaves.querysets.leaves import LeaveQuerySet


class Leave(SoftDeleteModel):
    uuid = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )

    employee = models.ForeignKey(
        Employee,
        on_delete=models.PROTECT,
        related_name="leave_requests",
    )

    leave_type = models.CharField(
        max_length=30,
        choices=LeaveTypeChoices.choices,
        db_index=True,
    )

    start_date = models.DateField(
        db_index=True,
    )

    end_date = models.DateField(
        db_index=True,
    )

    total_days = models.PositiveIntegerField(
        default=1,
    )

    reason = models.TextField(
        blank=True,
    )

    status = models.CharField(
        max_length=20,
        choices=LeaveStatusChoices.choices,
        default=LeaveStatusChoices.PENDING,
        db_index=True,
    )

    applied_at = models.DateTimeField(
        auto_now_add=True,
    )

    reviewed_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    reviewed_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        related_name="reviewed_leave_requests",
        null=True,
        blank=True,
    )

    reviewer_remarks = models.TextField(
        blank=True,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    objects = LeaveManager()

    all_objects = models.Manager.from_queryset(
        LeaveQuerySet
    )()

    from django.core.exceptions import ValidationError
    from django.utils import timezone

    def clean(self):
        errors = {}

        if (
                self.start_date
                and self.end_date
                and self.end_date < self.start_date
        ):
            errors["end_date"] = (
                "End date cannot be earlier than start date."
            )

        if self.start_date and self.start_date < timezone.localdate():
            # Historical leave may be needed for migrated records.
            # Enforce past-date rules at the API/service level instead.
            pass

        if errors:
            raise ValidationError(errors)

    class Meta:
        app_label = "leaves"
        db_table = "leave_requests"
        ordering = [
            "-applied_at",
            "-start_date",
        ]

        indexes = [
            models.Index(
                fields=[
                    "employee",
                    "start_date",
                    "end_date",
                ],
                name="leave_emp_dates_idx",
            ),
            models.Index(
                fields=[
                    "status",
                    "start_date",
                ],
                name="leave_status_start_idx",
            ),
            models.Index(
                fields=[
                    "leave_type",
                    "status",
                ],
                name="leave_type_status_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_date__gte=models.F("start_date")),
                name="leave_end_date_gte_start_date",
            ),
        ]

    def __str__(self):
        return (
            f"{self.employee.employee_code} - "
            f"{self.leave_type} - "
            f"{self.start_date} to {self.end_date}"
        )
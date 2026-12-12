
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from apps.core.models.soft_delete import SoftDeleteModel
from apps.core.models.timestamp import TimeStampedModel
from apps.employees.models import Employee


class EmployeeShiftAssignment(SoftDeleteModel, TimeStampedModel):
    """
    Assigns an individual employee a shift override for a defined period.
    """

    uuid = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )

    employee = models.ForeignKey(
        Employee,
        on_delete=models.PROTECT,
        related_name="shift_assignments",
    )

    shift = models.ForeignKey(
        "attendance.Shift",
        on_delete=models.PROTECT,
        related_name="employee_assignments",
    )

    effective_from = models.DateField()

    effective_to = models.DateField(
        null=True,
        blank=True,
    )

    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="employee_shift_assignments",
    )

    remarks = models.TextField(
        blank=True,
    )

    is_active = models.BooleanField(
        default=True,
        db_index=True,
    )

    class Meta:
        db_table = "employee_shift_assignments"
        ordering = ["-effective_from"]

        constraints = [
            models.UniqueConstraint(
                fields=["employee", "effective_from"],
                condition=Q(is_deleted=False),
                name="unique_employee_shift_start",
            ),
        ]

        indexes = [
            models.Index(
                fields=["employee", "effective_from", "effective_to"],
                name="emp_shift_effective_idx",
            ),
        ]

    def clean(self):
        super().clean()

        errors = {}

        if self.effective_to and self.effective_to < self.effective_from:
            errors["effective_to"] = (
                "Effective end date cannot be earlier than start date."
            )

        if self.employee_id and self.shift_id:
            if (
                self.employee.organization_id
                != self.shift.organization_id
            ):
                errors["shift"] = (
                    "Shift must belong to the employee's organization."
                )

        if self.employee_id and self.effective_from:
            overlapping = (
                EmployeeShiftAssignment.objects.filter(
                    employee_id=self.employee_id,
                    is_active=True,
                )
                .filter(
                    Q(effective_to__isnull=True)
                    | Q(effective_to__gte=self.effective_from)
                )
            )
            if self.effective_to is not None:
                overlapping = overlapping.filter(
                    effective_from__lte=self.effective_to
                )

            if self.pk:
                overlapping = overlapping.exclude(pk=self.pk)

            if overlapping.exists():
                errors["effective_from"] = (
                    "An overlapping active shift assignment already exists "
                    "for this employee."
                )

        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return (
            f"{self.employee.employee_code} - {self.shift.name} "
            f"({self.effective_from})"
        )


import uuid

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from apps.core.models.soft_delete import SoftDeleteModel
from apps.core.models.timestamp import TimeStampedModel
from apps.organization.models import Organization
from apps.designations.models import Designation


class DesignationShiftAssignment(SoftDeleteModel, TimeStampedModel):
    """
    Assigns a shift to a designation for a defined period.
    """

    uuid = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )

    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="designation_shift_assignments",
    )

    designation = models.ForeignKey(
        Designation,
        on_delete=models.PROTECT,
        related_name="shift_assignments",
    )

    shift = models.ForeignKey(
        "attendance.Shift",
        on_delete=models.PROTECT,
        related_name="designation_assignments",
    )

    effective_from = models.DateField()

    effective_to = models.DateField(
        null=True,
        blank=True,
    )

    is_active = models.BooleanField(
        default=True,
        db_index=True,
    )

    class Meta:
        db_table = "designation_shift_assignments"
        ordering = ["-effective_from"]

        constraints = [
            models.UniqueConstraint(
                fields=["designation", "effective_from"],
                condition=Q(is_deleted=False),
                name="unique_designation_shift_start",
            ),
        ]

        indexes = [
            models.Index(
                fields=["designation", "effective_from", "effective_to"],
                name="desig_shift_effective_idx",
            ),
        ]

    def clean(self):
        super().clean()

        errors = {}

        if self.effective_to and self.effective_to < self.effective_from:
            errors["effective_to"] = (
                "Effective end date cannot be earlier than start date."
            )

        if self.organization_id and self.designation_id:
            if self.designation.organization_id != self.organization_id:
                errors["designation"] = (
                    "Designation must belong to the selected organization."
                )

        if self.organization_id and self.shift_id:
            if self.shift.organization_id != self.organization_id:
                errors["shift"] = (
                    "Shift must belong to the selected organization."
                )

        if self.designation_id and self.effective_from:
            overlapping = (
                DesignationShiftAssignment.objects.filter(
                    designation_id=self.designation_id,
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
                    "for this designation."
                )

        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return (
            f"{self.designation.name} - {self.shift.name} "
            f"({self.effective_from})"
        )

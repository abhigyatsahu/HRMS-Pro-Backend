
import uuid

from django.db import models

from apps.core.models.soft_delete import SoftDeleteModel
from apps.core.models.timestamp import TimeStampedModel
from apps.organization.models import Organization


class Shift(SoftDeleteModel, TimeStampedModel):
    """
    Represents a reusable work shift belonging to an organization.
    """

    uuid = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )

    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="attendance_shifts",
    )

    name = models.CharField(
        max_length=100,
    )

    code = models.CharField(
        max_length=30,
    )

    start_time = models.TimeField()

    end_time = models.TimeField()

    grace_period_minutes = models.PositiveIntegerField(
        default=15,
    )

    is_active = models.BooleanField(
        default=True,
        db_index=True,
    )

    class Meta:
        db_table = "attendance_shifts"
        ordering = ["name"]

        constraints = [
            models.UniqueConstraint(
                fields=["organization", "code"],
                condition=models.Q(is_deleted=False),
                name="unique_active_shift_code_per_org",
            ),
        ]

        indexes = [
            models.Index(
                fields=["organization", "is_active"],
                name="shift_org_active_idx",
            ),
        ]

    @property
    def is_overnight(self):
        return self.end_time <= self.start_time

    def __str__(self):
        return f"{self.organization.code} - {self.name}"

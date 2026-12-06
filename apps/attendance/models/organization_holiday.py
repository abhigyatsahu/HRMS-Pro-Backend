
import uuid

from django.core.exceptions import ValidationError
from django.db import models

from apps.core.models.soft_delete import SoftDeleteModel
from apps.core.models.timestamp import TimeStampedModel
from apps.organization.models import Organization


class OrganizationHoliday(SoftDeleteModel, TimeStampedModel):
    """
    Represents an organization-specific holiday.
    """

    uuid = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )

    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="attendance_holidays",
    )

    name = models.CharField(
        max_length=150,
    )

    holiday_date = models.DateField(
        db_index=True,
    )

    description = models.TextField(
        blank=True,
    )

    is_active = models.BooleanField(
        default=True,
        db_index=True,
    )

    class Meta:
        db_table = "organization_holidays"
        ordering = ["holiday_date"]

        constraints = [
            models.UniqueConstraint(
                fields=["organization", "holiday_date"],
                condition=models.Q(is_deleted=False),
                name="unique_holiday_date_per_org",
            ),
        ]

        indexes = [
            models.Index(
                fields=["organization", "holiday_date"],
                name="holiday_org_date_idx",
            ),
        ]

    def clean(self):
        super().clean()

        if not self.name.strip():
            raise ValidationError({
                "name": "Holiday name cannot be empty."
            })

    def __str__(self):
        return f"{self.name} - {self.holiday_date}"


import uuid

from django.db import models

from apps.core.models.soft_delete import SoftDeleteModel
from apps.core.models.timestamp import TimeStampedModel
from apps.organization.models import Organization
from django.core.exceptions import ValidationError
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

class OrganizationAttendanceConfig(
    SoftDeleteModel,
    TimeStampedModel,
):
    """
    Stores organization-wide attendance scheduling configuration.
    """

    class WeekDay(models.TextChoices):
        MONDAY = "MON", "Monday"
        TUESDAY = "TUE", "Tuesday"
        WEDNESDAY = "WED", "Wednesday"
        THURSDAY = "THU", "Thursday"
        FRIDAY = "FRI", "Friday"
        SATURDAY = "SAT", "Saturday"
        SUNDAY = "SUN", "Sunday"

    uuid = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )

    organization = models.OneToOneField(
        Organization,
        on_delete=models.PROTECT,
        related_name="attendance_config",
    )

    timezone = models.CharField(
        max_length=50,
        default="Asia/Kolkata",
    )

    working_days = models.JSONField(
        default=list,
    )

    default_shift = models.ForeignKey(
        "attendance.Shift",
        on_delete=models.PROTECT,
        related_name="default_for_configurations",
    )

    is_active = models.BooleanField(
        default=True,
        db_index=True,
    )

    class Meta:
        db_table = "organization_attendance_configs"

    def __str__(self):
        return f"{self.organization.name} Attendance Configuration"

    def clean(self):
        super().clean()

        errors = {}

        valid_days = {
            day.value for day in self.WeekDay
        }

        if not isinstance(self.working_days, list):
            errors["working_days"] = (
                "Working days must be a list."
            )
        else:
            invalid_days = (
                    set(self.working_days) - valid_days
            )

            if invalid_days:
                errors["working_days"] = (
                    f"Invalid working days: {sorted(invalid_days)}"
                )

            if len(self.working_days) != len(set(self.working_days)):
                errors["working_days"] = (
                    "Duplicate working days are not allowed."
                )

        try:
            ZoneInfo(self.timezone)
        except (ZoneInfoNotFoundError, ValueError, TypeError):
            errors["timezone"] = (
                "Enter a valid timezone identifier."
            )

        if self.organization_id and self.default_shift_id:
            if (
                    self.default_shift.organization_id
                    != self.organization_id
            ):
                errors["default_shift"] = (
                    "Default shift must belong to the selected organization."
                )

        if errors:
            raise ValidationError(errors)



from datetime import date, timedelta

from django.test import TestCase

from apps.common.choices.leave import (
    LeaveStatusChoices,
    LeaveTypeChoices,
)
from apps.leaves.models import Leave


class LeaveModelTests(TestCase):
    """Tests for Leave model behavior."""

    def test_leave_model_has_expected_fields(self):
        field_names = {
            field.name
            for field in Leave._meta.get_fields()
        }

        expected_fields = {
            "uuid",
            "employee",
            "leave_type",
            "start_date",
            "end_date",
            "total_days",
            "reason",
            "status",
            "applied_at",
            "reviewed_at",
            "reviewed_by",
            "reviewer_remarks",
            "created_at",
            "updated_at",
            "is_deleted",
            "deleted_at",
        }

        self.assertTrue(expected_fields.issubset(field_names))

    def test_leave_status_choices_are_defined(self):
        expected_statuses = {
            "PENDING",
            "APPROVED",
            "REJECTED",
            "CANCELLED",
        }

        actual_statuses = {
            choice.value
            for choice in LeaveStatusChoices
        }

        self.assertEqual(actual_statuses, expected_statuses)

    def test_leave_type_choices_are_defined(self):
        expected_types = {
            "CASUAL",
            "SICK",
            "EARNED",
            "PAID",
            "UNPAID",
            "MATERNITY",
            "PATERNITY",
            "COMPENSATORY",
        }

        actual_types = {
            choice.value
            for choice in LeaveTypeChoices
        }

        self.assertEqual(actual_types, expected_types)

    def test_leave_defaults_to_pending(self):
        field = Leave._meta.get_field("status")

        self.assertEqual(
            field.default,
            LeaveStatusChoices.PENDING,
        )

    def test_leave_has_soft_delete_fields(self):
        self.assertTrue(
            Leave._meta.get_field("is_deleted").default is False
        )

        self.assertTrue(
            Leave._meta.get_field("deleted_at").null
        )

    def test_leave_table_name(self):
        self.assertEqual(
            Leave._meta.db_table,
            "leave_requests",
        )

    def test_leave_has_expected_date_field_types(self):
        self.assertIsInstance(
            Leave._meta.get_field("start_date"),
            __import__(
                "django.db.models",
                fromlist=["DateField"],
            ).DateField,
        )

        self.assertIsInstance(
            Leave._meta.get_field("end_date"),
            __import__(
                "django.db.models",
                fromlist=["DateField"],
            ).DateField,
        )

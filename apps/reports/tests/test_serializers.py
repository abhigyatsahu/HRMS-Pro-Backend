
import uuid
from datetime import date

from django.test import TestCase

from apps.reports.serializers import (
    AttendanceMonthlyFilterSerializer,
    AttendanceReportFilterSerializer,
    EmployeeReportFilterSerializer,
    LeaveReportFilterSerializer,
    NewJoinerReportFilterSerializer,
    PayrollReportFilterSerializer,
)


class EmployeeReportFilterSerializerTests(TestCase):

    def test_valid_filters(self):
        serializer = EmployeeReportFilterSerializer(data={
            "department": str(uuid.uuid4()),
            "branch": str(uuid.uuid4()),
            "designation": str(uuid.uuid4()),
            "employment_status": "ACTIVE",
            "employment_type": "FULL TIME",
            "joining_date_from": "2026-01-01",
            "joining_date_to": "2026-12-31",
            "search": "Amit",
        })

        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_invalid_department_id(self):
        serializer = EmployeeReportFilterSerializer(
            data={"department": "not-a-valid-uuid"}
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("department", serializer.errors)

    def test_invalid_joining_date_range(self):
        serializer = EmployeeReportFilterSerializer(data={
            "joining_date_from": "2026-12-31",
            "joining_date_to": "2026-01-01",
        })

        self.assertFalse(serializer.is_valid())
        self.assertIn("joining_date_to", serializer.errors)


class NewJoinerReportFilterSerializerTests(TestCase):

    def test_valid_date_range(self):
        serializer = NewJoinerReportFilterSerializer(data={
            "start_date": "2026-01-01",
            "end_date": "2026-12-31",
        })

        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_invalid_date_range(self):
        serializer = NewJoinerReportFilterSerializer(data={
            "start_date": "2026-12-31",
            "end_date": "2026-01-01",
        })

        self.assertFalse(serializer.is_valid())
        self.assertIn("end_date", serializer.errors)

from django.db import models


class LeaveTypeChoices(models.TextChoices):
    CASUAL = "CASUAL", "Casual Leave"
    SICK = "SICK", "Sick Leave"
    EARNED = "EARNED", "Earned Leave"
    PAID = "PAID", "Paid Leave"
    UNPAID = "UNPAID", "Unpaid Leave"
    MATERNITY = "MATERNITY", "Maternity Leave"
    PATERNITY = "PATERNITY", "Paternity Leave"
    COMPENSATORY = "COMPENSATORY", "Compensatory Leave"


class LeaveStatusChoices(models.TextChoices):
    PENDING = "PENDING", "Pending"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"
    CANCELLED = "CANCELLED", "Cancelled"
from datetime import date

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.common.choices.leave import LeaveStatusChoices
from apps.employees.models import Employee
from apps.leaves.models import Leave
import logging
from apps.accounts.models import User
from apps.notifications.models import Notification
from apps.notifications.services import NotificationService
from django.db import transaction

from apps.notifications.models import Notification
logger = logging.getLogger(__name__)
class LeaveService:

    @staticmethod
    def _calculate_total_days(start_date, end_date):
        if end_date < start_date:
            raise ValidationError({
                "end_date": (
                    "End date cannot be earlier than start date."
                )
            })

        return (end_date - start_date).days + 1

    @staticmethod
    def _validate_no_overlap(
        *,
        employee,
        start_date,
        end_date,
        exclude_leave_id=None,
    ):
        queryset = Leave.objects.filter(
            employee=employee,
            status__in=[
                LeaveStatusChoices.PENDING,
                LeaveStatusChoices.APPROVED,
            ],
            start_date__lte=end_date,
            end_date__gte=start_date,
        )

        if exclude_leave_id is not None:
            queryset = queryset.exclude(
                pk=exclude_leave_id
            )

        if queryset.exists():
            raise ValidationError({
                "start_date": (
                    "This employee already has a pending or "
                    "approved leave request overlapping these dates."
                )
            })

    @staticmethod
    @transaction.atomic
    def create_leave(*, validated_data):
        data = validated_data.copy()
        employee = data["employee"]

        # Serialize leave changes for this employee.
        Employee.objects.select_for_update().get(
            pk=employee.pk
        )

        start_date = data["start_date"]
        end_date = data["end_date"]

        total_days = LeaveService._calculate_total_days(
            start_date,
            end_date,
        )

        LeaveService._validate_no_overlap(
            employee=employee,
            start_date=start_date,
            end_date=end_date,
        )

        data["total_days"] = total_days
        data["status"] = LeaveStatusChoices.PENDING

        leave = Leave.objects.create(**data)

        manager = employee.reporting_manager

        if manager and manager.user_id:
            LeaveService._schedule_leave_notification(
                recipient_id=manager.user_id,
                title="New Leave Application",
                message=(
                    f"{employee.full_name} has submitted a leave application "
                    f"from {leave.start_date} to {leave.end_date}."
                ),
            )

        return leave

    @staticmethod
    @transaction.atomic
    def update_leave(*, leave, validated_data):
        # Keep the lock order consistent with creation and review.
        Employee.objects.select_for_update().get(
            pk=leave.employee_id
        )

        leave = Leave.objects.select_for_update().get(
            pk=leave.pk,
        )

        if leave.status != LeaveStatusChoices.PENDING:
            raise ValidationError(
                "Only pending leave requests can be updated."
            )

        data = validated_data.copy()

        start_date = data.get(
            "start_date",
            leave.start_date,
        )
        end_date = data.get(
            "end_date",
            leave.end_date,
        )

        data["total_days"] = LeaveService._calculate_total_days(
            start_date,
            end_date,
        )

        LeaveService._validate_no_overlap(
            employee=leave.employee,
            start_date=start_date,
            end_date=end_date,
            exclude_leave_id=leave.pk,
        )

        for field, value in data.items():
            setattr(leave, field, value)

        leave.full_clean()
        leave.save()

        return leave

    @staticmethod
    @transaction.atomic
    def delete_leave(*, leave):
        Employee.objects.select_for_update().get(
            pk=leave.employee_id
        )

        leave = Leave.objects.select_for_update().get(
            pk=leave.pk,
        )

        if leave.status == LeaveStatusChoices.APPROVED:
            raise ValidationError(
                "Approved leave cannot be deleted."
            )

        leave.delete()
        return leave

    @staticmethod
    @transaction.atomic
    def restore_leave(*, leave):
        if not leave.is_deleted:
            raise ValidationError(
                "Leave request is already active."
            )

        Employee.objects.select_for_update().get(
            pk=leave.employee_id
        )

        leave = Leave.all_objects.select_for_update().get(
            pk=leave.pk,
        )

        if not leave.is_deleted:
            raise ValidationError(
                "Leave request is already active."
            )

        if leave.status in (
            LeaveStatusChoices.PENDING,
            LeaveStatusChoices.APPROVED,
        ):
            LeaveService._validate_no_overlap(
                employee=leave.employee,
                start_date=leave.start_date,
                end_date=leave.end_date,
                exclude_leave_id=leave.pk,
            )

        leave.restore()
        return leave

    @staticmethod
    @transaction.atomic
    def review_leave(*, leave, reviewer, action, remarks=""):
        employee = Employee.objects.select_for_update().get(
            pk=leave.employee_id
        )

        leave = Leave.objects.select_for_update().get(
            pk=leave.pk,
        )

        LeaveService._ensure_pending(leave)

        # Prevent employees from reviewing their own leave requests
        if employee.user_id and employee.user_id == reviewer.pk:
            raise ValidationError({
                "reviewer": "You cannot approve or reject your own leave request."
            })

        if action == "approve":
            LeaveService._validate_no_overlap(
                employee=leave.employee,
                start_date=leave.start_date,
                end_date=leave.end_date,
                exclude_leave_id=leave.pk,
            )

            leave.status = LeaveStatusChoices.APPROVED

        elif action == "reject":
            if not remarks.strip():
                raise ValidationError({
                    "reviewer_remarks": (
                        "Remarks are required when rejecting leave."
                    )
                })

            leave.status = LeaveStatusChoices.REJECTED

        else:
            raise ValidationError("Invalid review action.")

        leave.reviewed_by = reviewer
        leave.reviewed_at = timezone.now()
        leave.reviewer_remarks = remarks

        leave.save(update_fields=[
            "status",
            "reviewed_by",
            "reviewed_at",
            "reviewer_remarks",
            "updated_at",
        ])

        if action == "approve":
            LeaveService._schedule_leave_notification(
                recipient_id=employee.user_id,
                title="Leave Application Approved",
                message=(
                    f"Your leave application from {leave.start_date} "
                    f"to {leave.end_date} has been approved."
                ),
            )

        elif action == "reject":
            LeaveService._schedule_leave_notification(
                recipient_id=employee.user_id,
                title="Leave Application Rejected",
                message=(
                    f"Your leave application from {leave.start_date} "
                    f"to {leave.end_date} has been rejected. "
                    f"Remarks: {remarks}"
                ),
            )

        return leave

    @staticmethod
    @transaction.atomic
    def approve_leave(*, leave, reviewer, remarks=""):
        return LeaveService.review_leave(
            leave=leave,
            reviewer=reviewer,
            action="approve",
            remarks=remarks,
        )

    @staticmethod
    @transaction.atomic
    def reject_leave(*, leave, reviewer, remarks=""):
        return LeaveService.review_leave(
            leave=leave,
            reviewer=reviewer,
            action="reject",
            remarks=remarks,
        )

    @staticmethod
    @transaction.atomic
    def cancel_leave(*, leave):
        employee = Employee.objects.select_for_update().get(
            pk=leave.employee_id
        )

        leave = Leave.objects.select_for_update().get(
            pk=leave.pk,
        )

        if leave.status not in (
                LeaveStatusChoices.PENDING,
                LeaveStatusChoices.APPROVED,
        ):
            raise ValidationError(
                "Only pending or approved leave can be cancelled."
            )

        leave.status = LeaveStatusChoices.CANCELLED
        leave.save(update_fields=[
            "status",
            "updated_at",
        ])

        manager = employee.reporting_manager

        if manager and manager.user_id:
            LeaveService._schedule_leave_notification(
                recipient_id=manager.user_id,
                title="Leave Application Cancelled",
                message=(
                    f"{employee.full_name} has cancelled their leave "
                    f"application from {leave.start_date} "
                    f"to {leave.end_date}."
                ),
            )

        return leave

    @staticmethod
    def _ensure_pending(leave):
        if leave.status != LeaveStatusChoices.PENDING:
            raise ValidationError(
                "Only pending leave requests can be reviewed."
            )


    @staticmethod
    def _schedule_leave_notification(
        *,
        recipient_id,
        title,
        message,
    ):
        if not recipient_id:
            return

        def create_notification():
            try:
                recipient = User.objects.filter(
                    pk=recipient_id,
                    is_active=True,
                ).first()

                if not recipient:
                    return

                NotificationService.create_notification(
                    recipient=recipient,
                    title=title,
                    message=message,
                    notification_type=Notification.NotificationType.LEAVE,
                    source=Notification.Source.AUTOMATIC,
                    in_app_enabled=True,
                    email_enabled=True,
                )

            except Exception:
                logger.exception(
                    "Failed to create automatic leave notification. "
                    "Recipient ID: %s",
                    recipient_id,
                )

        transaction.on_commit(create_notification)


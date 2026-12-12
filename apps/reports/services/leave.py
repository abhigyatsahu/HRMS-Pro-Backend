from django.db.models import Count, Q, Sum
from django.db.models.functions import Coalesce, TruncMonth

from apps.common.choices.leave import LeaveStatusChoices
from apps.leaves.models import Leave


class LeaveReportService:
    """
    Read-only reporting services for leave applications and utilization.
    """

    @staticmethod
    def get_base_queryset(*, organization=None, manager_employee=None):
        queryset = Leave.objects.select_related(
            "employee",
            "employee__organization",
            "employee__branch",
            "employee__department",
            "employee__designation",
            "reviewed_by",
        ).filter(employee__is_deleted=False)

        if organization is not None:
            queryset = queryset.filter(employee__organization=organization)

        if manager_employee is not None:
            queryset = queryset.filter(
                Q(employee=manager_employee)
                | Q(employee__reporting_manager=manager_employee)
            )

        return queryset

    @classmethod
    def apply_filters(
        cls,
        queryset,
        *,
        start_date=None,
        end_date=None,
        year=None,
        month=None,
        employee_uuid=None,
        department_uuid=None,
        designation_uuid=None,
        branch_uuid=None,
        leave_type=None,
        status=None,
        search=None,
    ):
        if start_date:
            queryset = queryset.filter(end_date__gte=start_date)

        if end_date:
            queryset = queryset.filter(start_date__lte=end_date)

        if year:
            queryset = queryset.filter(start_date__year=year)

        if month:
            queryset = queryset.filter(start_date__month=month)

        if employee_uuid:
            queryset = queryset.filter(employee__uuid=employee_uuid)

        if department_uuid:
            queryset = queryset.filter(employee__department__uuid=department_uuid)

        if designation_uuid:
            queryset = queryset.filter(employee__designation__uuid=designation_uuid)

        if branch_uuid:
            queryset = queryset.filter(employee__branch__uuid=branch_uuid)

        if leave_type:
            queryset = queryset.filter(leave_type=leave_type)

        if status:
            queryset = queryset.filter(status=status)

        if search:
            term = search.strip()
            if term:
                queryset = queryset.filter(
                    Q(employee__employee_code__icontains=term)
                    | Q(employee__first_name__icontains=term)
                    | Q(employee__last_name__icontains=term)
                    | Q(reason__icontains=term)
                )

        return queryset

    @classmethod
    def _filtered_queryset(cls, *, organization=None, manager_employee=None, **filters):
        queryset = cls.get_base_queryset(
            organization=organization,
            manager_employee=manager_employee,
        )
        return cls.apply_filters(queryset, **filters)

    @classmethod
    def get_applications(cls, *, organization=None, manager_employee=None, **filters):
        return cls._filtered_queryset(
            organization=organization,
            manager_employee=manager_employee,
            **filters,
        ).order_by("-applied_at", "-start_date")

    @classmethod
    def get_employee_wise_report(
        cls,
        *,
        organization=None,
        manager_employee=None,
        **filters,
    ):
        queryset = cls._filtered_queryset(
            organization=organization,
            manager_employee=manager_employee,
            **filters,
        )

        rows = (
            queryset.values(
                "employee__uuid",
                "employee__employee_code",
                "employee__first_name",
                "employee__middle_name",
                "employee__last_name",
                "employee__department__name",
                "employee__designation__name",
            )
            .annotate(
                total_requests=Count("id"),
                total_leave_days=Coalesce(Sum("total_days"), 0),
                approved_requests=Count(
                    "id", filter=Q(status=LeaveStatusChoices.APPROVED)
                ),
                approved_days=Coalesce(
                    Sum(
                        "total_days",
                        filter=Q(status=LeaveStatusChoices.APPROVED),
                    ),
                    0,
                ),
                pending_requests=Count(
                    "id", filter=Q(status=LeaveStatusChoices.PENDING)
                ),
                pending_days=Coalesce(
                    Sum(
                        "total_days",
                        filter=Q(status=LeaveStatusChoices.PENDING),
                    ),
                    0,
                ),
                rejected_requests=Count(
                    "id", filter=Q(status=LeaveStatusChoices.REJECTED)
                ),
                cancelled_requests=Count(
                    "id", filter=Q(status=LeaveStatusChoices.CANCELLED)
                ),
            )
            .order_by("employee__employee_code")
        )

        result = []
        for row in rows:
            full_name = " ".join(
                part
                for part in [
                    row.pop("employee__first_name", ""),
                    row.pop("employee__middle_name", ""),
                    row.pop("employee__last_name", ""),
                ]
                if part
            )
            row["employee_name"] = full_name
            row["total_days"] = row.pop("total_leave_days")
            result.append(row)
        return result

    @classmethod
    def get_department_wise_report(
        cls,
        *,
        organization=None,
        manager_employee=None,
        **filters,
    ):
        queryset = cls._filtered_queryset(
            organization=organization,
            manager_employee=manager_employee,
            **filters,
        )

        rows = list(
            queryset.values(
                "employee__department__uuid",
                "employee__department__name",
            )
            .annotate(
                total_requests=Count("id"),
                total_leave_days=Coalesce(Sum("total_days"), 0),
                approved_requests=Count(
                    "id", filter=Q(status=LeaveStatusChoices.APPROVED)
                ),
                approved_days=Coalesce(
                    Sum(
                        "total_days",
                        filter=Q(status=LeaveStatusChoices.APPROVED),
                    ),
                    0,
                ),
                pending_requests=Count(
                    "id", filter=Q(status=LeaveStatusChoices.PENDING)
                ),
                rejected_requests=Count(
                    "id", filter=Q(status=LeaveStatusChoices.REJECTED)
                ),
            )
            .order_by("employee__department__name")
        )
        for row in rows:
            row["total_days"] = row.pop("total_leave_days")
        return rows

    @classmethod
    def get_leave_type_report(
        cls,
        *,
        organization=None,
        manager_employee=None,
        **filters,
    ):
        queryset = cls._filtered_queryset(
            organization=organization,
            manager_employee=manager_employee,
            **filters,
        )

        rows = list(
            queryset.values("leave_type")
            .annotate(
                total_requests=Count("id"),
                total_leave_days=Coalesce(Sum("total_days"), 0),
                approved_requests=Count(
                    "id", filter=Q(status=LeaveStatusChoices.APPROVED)
                ),
                approved_days=Coalesce(
                    Sum(
                        "total_days",
                        filter=Q(status=LeaveStatusChoices.APPROVED),
                    ),
                    0,
                ),
                pending_requests=Count(
                    "id", filter=Q(status=LeaveStatusChoices.PENDING)
                ),
                rejected_requests=Count(
                    "id", filter=Q(status=LeaveStatusChoices.REJECTED)
                ),
            )
            .order_by("leave_type")
        )
        for row in rows:
            row["total_days"] = row.pop("total_leave_days")
        return rows

    @classmethod
    def get_utilization_report(
        cls,
        *,
        organization=None,
        manager_employee=None,
        **filters,
    ):
        queryset = cls._filtered_queryset(
            organization=organization,
            manager_employee=manager_employee,
            **filters,
        )

        rows = (
            queryset.values(
                "employee__uuid",
                "employee__employee_code",
                "employee__first_name",
                "employee__middle_name",
                "employee__last_name",
                "employee__department__name",
                "leave_type",
            )
            .annotate(
                used_days=Coalesce(
                    Sum(
                        "total_days",
                        filter=Q(status=LeaveStatusChoices.APPROVED),
                    ),
                    0,
                ),
                pending_days=Coalesce(
                    Sum(
                        "total_days",
                        filter=Q(status=LeaveStatusChoices.PENDING),
                    ),
                    0,
                ),
                total_requests=Count("id"),
            )
            .order_by("employee__employee_code", "leave_type")
        )

        result = []
        for row in rows:
            full_name = " ".join(
                part
                for part in [
                    row.pop("employee__first_name", ""),
                    row.pop("employee__middle_name", ""),
                    row.pop("employee__last_name", ""),
                ]
                if part
            )
            row["employee_name"] = full_name
            result.append(row)
        return result

    @classmethod
    def get_summary(
        cls,
        *,
        organization=None,
        manager_employee=None,
        **filters,
    ):
        queryset = cls._filtered_queryset(
            organization=organization,
            manager_employee=manager_employee,
            **filters,
        )

        totals = queryset.aggregate(
            total_requests=Count("id"),
            total_leave_days=Coalesce(Sum("total_days"), 0),
            approved_requests=Count(
                "id", filter=Q(status=LeaveStatusChoices.APPROVED)
            ),
            approved_days=Coalesce(
                Sum("total_days", filter=Q(status=LeaveStatusChoices.APPROVED)),
                0,
            ),
            pending_requests=Count(
                "id", filter=Q(status=LeaveStatusChoices.PENDING)
            ),
            pending_days=Coalesce(
                Sum("total_days", filter=Q(status=LeaveStatusChoices.PENDING)),
                0,
            ),
            rejected_requests=Count(
                "id", filter=Q(status=LeaveStatusChoices.REJECTED)
            ),
            cancelled_requests=Count(
                "id", filter=Q(status=LeaveStatusChoices.CANCELLED)
            ),
        )
        totals["total_days"] = totals.pop("total_leave_days")

        monthly_breakdown = list(
            queryset.annotate(month_start=TruncMonth("start_date"))
            .values("month_start")
            .annotate(
                total_requests=Count("id"),
                approved_days=Coalesce(
                    Sum(
                        "total_days",
                        filter=Q(status=LeaveStatusChoices.APPROVED),
                    ),
                    0,
                ),
                pending_requests=Count(
                    "id", filter=Q(status=LeaveStatusChoices.PENDING)
                ),
            )
            .order_by("month_start")
        )
        for item in monthly_breakdown:
            month_start = item.pop("month_start")
            item["month"] = month_start.strftime("%Y-%m") if month_start else None

        return {
            "summary": totals,
            "monthly_breakdown": monthly_breakdown,
        }

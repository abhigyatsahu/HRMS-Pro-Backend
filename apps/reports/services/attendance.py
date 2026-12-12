import calendar
from datetime import date, timedelta

from django.db.models import Avg, Count, DurationField, ExpressionWrapper, F, Q, Sum
from django.db.models.functions import Coalesce

from apps.attendance.models import Attendance
from apps.common.choices.attendance import AttendanceStatusChoices


class AttendanceReportService:
    """
    Read-only reporting services for attendance records.
    Uses existing Attendance & Shift models without duplicating schedule rules.
    """

    @staticmethod
    def get_base_queryset(*, organization=None, manager_employee=None):
        queryset = Attendance.objects.select_related(
            "employee",
            "employee__organization",
            "employee__branch",
            "employee__department",
            "employee__designation",
            "shift",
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
        employee_uuid=None,
        department_uuid=None,
        designation_uuid=None,
        branch_uuid=None,
        status=None,
        shift_uuid=None,
        search=None,
    ):
        if start_date:
            queryset = queryset.filter(attendance_date__gte=start_date)

        if end_date:
            queryset = queryset.filter(attendance_date__lte=end_date)

        if employee_uuid:
            queryset = queryset.filter(employee__uuid=employee_uuid)

        if department_uuid:
            queryset = queryset.filter(employee__department__uuid=department_uuid)

        if designation_uuid:
            queryset = queryset.filter(employee__designation__uuid=designation_uuid)

        if branch_uuid:
            queryset = queryset.filter(employee__branch__uuid=branch_uuid)

        if status:
            queryset = queryset.filter(status=status)

        if shift_uuid:
            queryset = queryset.filter(shift__uuid=shift_uuid)

        if search:
            term = search.strip()
            if term:
                queryset = queryset.filter(
                    Q(employee__employee_code__icontains=term)
                    | Q(employee__first_name__icontains=term)
                    | Q(employee__last_name__icontains=term)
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
    def get_summary(cls, *, organization=None, manager_employee=None, **filters):
        queryset = cls._filtered_queryset(
            organization=organization,
            manager_employee=manager_employee,
            **filters,
        )

        stats = queryset.aggregate(
            total_records=Count("id"),
            present_count=Count(
                "id",
                filter=Q(status=AttendanceStatusChoices.PRESENT),
            ),
            absent_count=Count(
                "id",
                filter=Q(status=AttendanceStatusChoices.ABSENT),
            ),
            half_day_count=Count(
                "id",
                filter=Q(status=AttendanceStatusChoices.HALF_DAY),
            ),
            on_leave_count=Count(
                "id",
                filter=Q(status=AttendanceStatusChoices.ON_LEAVE),
            ),
            wfh_count=Count(
                "id",
                filter=Q(status=AttendanceStatusChoices.WORK_FROM_HOME),
            ),
            holiday_count=Count(
                "id",
                filter=Q(status=AttendanceStatusChoices.HOLIDAY),
            ),
            week_off_count=Count(
                "id",
                filter=Q(status=AttendanceStatusChoices.WEEK_OFF),
            ),
            late_count=Count("id", filter=Q(is_late=True)),
            early_checkout_count=Count("id", filter=Q(is_early_checkout=True)),
            missing_check_in_count=Count(
                "id",
                filter=Q(
                    check_in__isnull=True,
                    status__in=[
                        AttendanceStatusChoices.PRESENT,
                        AttendanceStatusChoices.HALF_DAY,
                        AttendanceStatusChoices.WORK_FROM_HOME,
                    ],
                ),
            ),
            missing_check_out_count=Count(
                "id",
                filter=Q(
                    check_in__isnull=False,
                    check_out__isnull=True,
                ),
            ),
            total_work_duration=Coalesce(
                Sum("work_duration"),
                timedelta(0),
                output_field=DurationField(),
            ),
            average_work_duration=Avg("work_duration"),
        )

        total_seconds = int(stats["total_work_duration"].total_seconds())
        avg_dur = stats["average_work_duration"]
        avg_seconds = int(avg_dur.total_seconds()) if avg_dur else 0

        stats["total_work_hours"] = round(total_seconds / 3600, 2)
        stats["average_work_hours"] = round(avg_seconds / 3600, 2)
        stats.pop("total_work_duration", None)
        stats.pop("average_work_duration", None)
        return stats

    @classmethod
    def get_daily_records(
        cls,
        *,
        target_date,
        organization=None,
        manager_employee=None,
        **filters,
    ):
        queryset = cls._filtered_queryset(
            organization=organization,
            manager_employee=manager_employee,
            start_date=target_date,
            end_date=target_date,
            **filters,
        )
        return queryset.order_by("employee__employee_code")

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
                "employee__branch__name",
            )
            .annotate(
                total_records=Count("id"),
                present_days=Count(
                    "id",
                    filter=Q(status=AttendanceStatusChoices.PRESENT),
                ),
                wfh_days=Count(
                    "id",
                    filter=Q(status=AttendanceStatusChoices.WORK_FROM_HOME),
                ),
                half_days=Count(
                    "id",
                    filter=Q(status=AttendanceStatusChoices.HALF_DAY),
                ),
                absent_days=Count(
                    "id",
                    filter=Q(status=AttendanceStatusChoices.ABSENT),
                ),
                leave_days=Count(
                    "id",
                    filter=Q(status=AttendanceStatusChoices.ON_LEAVE),
                ),
                late_days=Count("id", filter=Q(is_late=True)),
                early_checkout_days=Count(
                    "id", filter=Q(is_early_checkout=True)
                ),
                missing_checkout_days=Count(
                    "id",
                    filter=Q(check_in__isnull=False, check_out__isnull=True),
                ),
                total_work_duration=Coalesce(
                    Sum("work_duration"),
                    timedelta(0),
                    output_field=DurationField(),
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
            duration = row.pop("total_work_duration")
            row["employee_name"] = full_name
            row["total_work_hours"] = round(duration.total_seconds() / 3600, 2)
            result.append(row)
        return result

    @classmethod
    def get_monthly_report(
        cls,
        *,
        month,
        year,
        organization=None,
        manager_employee=None,
        **filters,
    ):
        _, last_day = calendar.monthrange(year, month)
        start_date = date(year, month, 1)
        end_date = date(year, month, last_day)
        filters.pop("start_date", None)
        filters.pop("end_date", None)
        return cls.get_employee_wise_report(
            organization=organization,
            manager_employee=manager_employee,
            start_date=start_date,
            end_date=end_date,
            **filters,
        )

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

        return list(
            queryset.values(
                "employee__department__uuid",
                "employee__department__name",
            )
            .annotate(
                total_records=Count("id"),
                present_count=Count(
                    "id",
                    filter=Q(status=AttendanceStatusChoices.PRESENT),
                ),
                wfh_count=Count(
                    "id",
                    filter=Q(status=AttendanceStatusChoices.WORK_FROM_HOME),
                ),
                half_day_count=Count(
                    "id",
                    filter=Q(status=AttendanceStatusChoices.HALF_DAY),
                ),
                absent_count=Count(
                    "id",
                    filter=Q(status=AttendanceStatusChoices.ABSENT),
                ),
                on_leave_count=Count(
                    "id",
                    filter=Q(status=AttendanceStatusChoices.ON_LEAVE),
                ),
                late_count=Count("id", filter=Q(is_late=True)),
                early_checkout_count=Count(
                    "id", filter=Q(is_early_checkout=True)
                ),
            )
            .order_by("employee__department__name")
        )

    @classmethod
    def get_shift_wise_report(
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

        return list(
            queryset.values(
                "shift__uuid",
                "shift__name",
                "shift__code",
            )
            .annotate(
                total_records=Count("id"),
                present_count=Count(
                    "id",
                    filter=Q(status=AttendanceStatusChoices.PRESENT),
                ),
                absent_count=Count(
                    "id",
                    filter=Q(status=AttendanceStatusChoices.ABSENT),
                ),
                late_count=Count("id", filter=Q(is_late=True)),
                early_checkout_count=Count(
                    "id", filter=Q(is_early_checkout=True)
                ),
            )
            .order_by("shift__name")
        )

    @classmethod
    def get_present_absent_records(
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
        if not filters.get("status"):
            queryset = queryset.filter(
                status__in=[
                    AttendanceStatusChoices.PRESENT,
                    AttendanceStatusChoices.ABSENT,
                    AttendanceStatusChoices.HALF_DAY,
                    AttendanceStatusChoices.WORK_FROM_HOME,
                ]
            )
        return queryset.order_by("-attendance_date", "employee__employee_code")

    @classmethod
    def get_late_arrivals(
        cls,
        *,
        organization=None,
        manager_employee=None,
        **filters,
    ):
        return (
            cls._filtered_queryset(
                organization=organization,
                manager_employee=manager_employee,
                **filters,
            )
            .filter(is_late=True)
            .order_by("-attendance_date", "employee__employee_code")
        )

    @classmethod
    def get_early_checkouts(
        cls,
        *,
        organization=None,
        manager_employee=None,
        **filters,
    ):
        return (
            cls._filtered_queryset(
                organization=organization,
                manager_employee=manager_employee,
                **filters,
            )
            .filter(is_early_checkout=True)
            .order_by("-attendance_date", "employee__employee_code")
        )

    @classmethod
    def get_missing_punches(
        cls,
        *,
        missing_type="any",
        organization=None,
        manager_employee=None,
        **filters,
    ):
        queryset = cls._filtered_queryset(
            organization=organization,
            manager_employee=manager_employee,
            **filters,
        ).exclude(
            status__in=[
                AttendanceStatusChoices.ABSENT,
                AttendanceStatusChoices.ON_LEAVE,
                AttendanceStatusChoices.HOLIDAY,
                AttendanceStatusChoices.WEEK_OFF,
            ]
        )

        if missing_type == "check_in":
            queryset = queryset.filter(check_in__isnull=True)
        elif missing_type == "check_out":
            queryset = queryset.filter(
                check_in__isnull=False, check_out__isnull=True
            )
        else:
            queryset = queryset.filter(
                Q(check_in__isnull=True) | Q(check_out__isnull=True)
            )

        return queryset.order_by("-attendance_date", "employee__employee_code")

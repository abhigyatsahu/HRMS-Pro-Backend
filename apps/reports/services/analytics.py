from datetime import date
from decimal import Decimal

from django.db.models import Count, DecimalField, Q, Sum
from django.db.models.functions import Coalesce, TruncMonth
from django.utils import timezone

from apps.attendance.models import Attendance
from apps.common.choices.attendance import AttendanceStatusChoices
from apps.common.choices.leave import LeaveStatusChoices
from apps.employees.models import Employee
from apps.leaves.models import Leave
from apps.payroll.models import PayrollRecord


ZERO_DECIMAL = Decimal("0.00")


class HRAnalyticsService:
    """
    Dashboard & HR analytics aggregations respecting role and organization scope.
    All totals are computed via PostgreSQL/Django ORM aggregations.
    """

    @staticmethod
    def _month_start(target_date):
        return date(target_date.year, target_date.month, 1)

    @classmethod
    def get_dashboard_overview(
        cls,
        *,
        user,
        organization=None,
        reference_date=None,
    ):
        today = reference_date or timezone.localdate()
        month_start = cls._month_start(today)
        role = getattr(user, "role", None)

        if role == "EMPLOYEE":
            employee = Employee.objects.filter(user=user).first()
            if employee is None:
                return {
                    "scope": "self",
                    "employees": None,
                    "attendance_today": None,
                    "attendance_month": None,
                    "leaves": None,
                    "payroll_summary": None,
                }

            att_month = Attendance.objects.filter(
                employee=employee,
                attendance_date__gte=month_start,
                attendance_date__lte=today,
            ).aggregate(
                total_records=Count("id"),
                present_days=Count(
                    "id",
                    filter=Q(
                        status__in=[
                            AttendanceStatusChoices.PRESENT,
                            AttendanceStatusChoices.WORK_FROM_HOME,
                        ]
                    ),
                ),
                late_days=Count("id", filter=Q(is_late=True)),
            )

            leave_stats = Leave.objects.filter(employee=employee).aggregate(
                total_requests=Count("id"),
                pending_requests=Count(
                    "id", filter=Q(status=LeaveStatusChoices.PENDING)
                ),
                approved_days_this_year=Coalesce(
                    Sum(
                        "total_days",
                        filter=Q(
                            status=LeaveStatusChoices.APPROVED,
                            start_date__year=today.year,
                        ),
                    ),
                    0,
                ),
            )

            return {
                "scope": "self",
                "employees": None,
                "attendance_today": Attendance.objects.filter(
                    employee=employee,
                    attendance_date=today,
                )
                .values("status", "is_late", "is_early_checkout")
                .first(),
                "attendance_month": att_month,
                "leaves": leave_stats,
                "payroll_summary": None,
            }

        emp_qs = Employee.objects.all()
        att_qs = Attendance.objects.filter(employee__is_deleted=False)
        leave_qs = Leave.objects.filter(employee__is_deleted=False)
        payroll_qs = PayrollRecord.objects.filter(employee__is_deleted=False)

        if organization is not None:
            emp_qs = emp_qs.filter(organization=organization)
            att_qs = att_qs.filter(employee__organization=organization)
            leave_qs = leave_qs.filter(employee__organization=organization)
            payroll_qs = payroll_qs.filter(
                payroll_period__organization=organization
            )

        scope = "organization" if organization is not None else "global"

        if role == "MANAGER":
            manager_employee = Employee.objects.filter(user=user).first()
            scope = "team"
            if manager_employee is None:
                return {
                    "scope": scope,
                    "employees": {
                        "total_employees": 0,
                        "active_employees": 0,
                        "inactive_employees": 0,
                    },
                    "department_distribution": [],
                    "attendance_today": {
                        "total_records": 0,
                        "present_count": 0,
                        "absent_count": 0,
                        "late_count": 0,
                    },
                    "attendance_month": {
                        "total_records": 0,
                        "present_count": 0,
                        "late_count": 0,
                    },
                    "leaves": {
                        "pending_requests": 0,
                        "approved_days_this_year": 0,
                    },
                    "payroll_summary": None,
                }

            team_filter = Q(id=manager_employee.id) | Q(
                reporting_manager=manager_employee
            )
            emp_qs = emp_qs.filter(team_filter)
            att_qs = att_qs.filter(
                Q(employee=manager_employee)
                | Q(employee__reporting_manager=manager_employee)
            )
            leave_qs = leave_qs.filter(
                Q(employee=manager_employee)
                | Q(employee__reporting_manager=manager_employee)
            )

        emp_summary = emp_qs.aggregate(
            total_employees=Count("id"),
            active_employees=Count(
                "id",
                filter=Q(is_active=True, employment_status="ACTIVE"),
            ),
            inactive_employees=Count(
                "id",
                filter=Q(is_active=False) | ~Q(employment_status="ACTIVE"),
            ),
        )

        dept_distribution = list(
            emp_qs.values("department__uuid", "department__name")
            .annotate(employee_count=Count("id"))
            .order_by("department__name")
        )

        att_today = att_qs.filter(attendance_date=today).aggregate(
            total_records=Count("id"),
            present_count=Count(
                "id",
                filter=Q(
                    status__in=[
                        AttendanceStatusChoices.PRESENT,
                        AttendanceStatusChoices.WORK_FROM_HOME,
                    ]
                ),
            ),
            absent_count=Count(
                "id", filter=Q(status=AttendanceStatusChoices.ABSENT)
            ),
            late_count=Count("id", filter=Q(is_late=True)),
        )

        att_month = att_qs.filter(
            attendance_date__gte=month_start,
            attendance_date__lte=today,
        ).aggregate(
            total_records=Count("id"),
            present_count=Count(
                "id",
                filter=Q(
                    status__in=[
                        AttendanceStatusChoices.PRESENT,
                        AttendanceStatusChoices.WORK_FROM_HOME,
                    ]
                ),
            ),
            late_count=Count("id", filter=Q(is_late=True)),
        )

        leave_summary = leave_qs.aggregate(
            pending_requests=Count(
                "id", filter=Q(status=LeaveStatusChoices.PENDING)
            ),
            approved_requests_this_month=Count(
                "id",
                filter=Q(
                    status=LeaveStatusChoices.APPROVED,
                    start_date__gte=month_start,
                    start_date__lte=today,
                ),
            ),
            approved_days_this_year=Coalesce(
                Sum(
                    "total_days",
                    filter=Q(
                        status=LeaveStatusChoices.APPROVED,
                        start_date__year=today.year,
                    ),
                ),
                0,
            ),
        )

        payroll_summary = None
        if role in {"SUPER_ADMIN", "ADMIN", "HR_MANAGER"}:
            payroll_summary = list(
                payroll_qs.filter(
                    payroll_period__year=today.year,
                    payroll_period__month=today.month,
                )
                .values("currency")
                .annotate(
                    employee_count=Count("id"),
                    total_gross_salary=Coalesce(
                        Sum("gross_salary"),
                        ZERO_DECIMAL,
                        output_field=DecimalField(
                            max_digits=16, decimal_places=2
                        ),
                    ),
                    total_net_salary=Coalesce(
                        Sum("net_salary"),
                        ZERO_DECIMAL,
                        output_field=DecimalField(
                            max_digits=16, decimal_places=2
                        ),
                    ),
                )
                .order_by("currency")
            )

        return {
            "scope": scope,
            "employees": emp_summary,
            "department_distribution": dept_distribution,
            "attendance_today": att_today,
            "attendance_month": att_month,
            "leaves": leave_summary,
            "payroll_summary": payroll_summary,
        }

    @classmethod
    def get_monthly_trends(cls, *, organization=None, year=None):
        target_year = year or timezone.localdate().year

        emp_qs = Employee.objects.filter(joining_date__year=target_year)
        att_qs = Attendance.objects.filter(
            employee__is_deleted=False,
            attendance_date__year=target_year,
        )
        leave_qs = Leave.objects.filter(
            employee__is_deleted=False,
            start_date__year=target_year,
        )
        payroll_qs = PayrollRecord.objects.filter(
            employee__is_deleted=False,
            payroll_period__year=target_year,
        )

        if organization is not None:
            emp_qs = emp_qs.filter(organization=organization)
            att_qs = att_qs.filter(employee__organization=organization)
            leave_qs = leave_qs.filter(employee__organization=organization)
            payroll_qs = payroll_qs.filter(
                payroll_period__organization=organization
            )

        joining_trends = [
            {
                "month": row["month_start"].strftime("%Y-%m"),
                "joiners_count": row["joiners_count"],
            }
            for row in emp_qs.annotate(month_start=TruncMonth("joining_date"))
            .values("month_start")
            .annotate(joiners_count=Count("id"))
            .order_by("month_start")
        ]

        attendance_trends = [
            {
                "month": row["month_start"].strftime("%Y-%m"),
                "total_records": row["total_records"],
                "present_count": row["present_count"],
                "late_count": row["late_count"],
            }
            for row in att_qs.annotate(
                month_start=TruncMonth("attendance_date")
            )
            .values("month_start")
            .annotate(
                total_records=Count("id"),
                present_count=Count(
                    "id",
                    filter=Q(
                        status__in=[
                            AttendanceStatusChoices.PRESENT,
                            AttendanceStatusChoices.WORK_FROM_HOME,
                        ]
                    ),
                ),
                late_count=Count("id", filter=Q(is_late=True)),
            )
            .order_by("month_start")
        ]

        leave_trends = [
            {
                "month": row["month_start"].strftime("%Y-%m"),
                "total_requests": row["total_requests"],
                "approved_days": row["approved_days"],
            }
            for row in leave_qs.annotate(month_start=TruncMonth("start_date"))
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
            )
            .order_by("month_start")
        ]

        payroll_trends = list(
            payroll_qs.values("payroll_period__month", "currency")
            .annotate(
                employee_count=Count("id"),
                total_gross_salary=Coalesce(
                    Sum("gross_salary"),
                    ZERO_DECIMAL,
                    output_field=DecimalField(max_digits=16, decimal_places=2),
                ),
                total_net_salary=Coalesce(
                    Sum("net_salary"),
                    ZERO_DECIMAL,
                    output_field=DecimalField(max_digits=16, decimal_places=2),
                ),
            )
            .order_by("payroll_period__month", "currency")
        )

        return {
            "year": target_year,
            "joining_trends": joining_trends,
            "attendance_trends": attendance_trends,
            "leave_trends": leave_trends,
            "payroll_trends": payroll_trends,
        }

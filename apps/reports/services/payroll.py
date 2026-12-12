from decimal import Decimal

from django.db.models import Count, DecimalField, Q, Sum
from django.db.models.functions import Coalesce

from apps.payroll.models import PayrollPeriod, PayrollRecord, Payslip


ZERO_DECIMAL = Decimal("0.00")


def _decimal_sum(field_name, filter_q=None):
    return Coalesce(
        Sum(field_name, filter=filter_q),
        ZERO_DECIMAL,
        output_field=DecimalField(max_digits=16, decimal_places=2),
    )


class PayrollReportService:
    """
    Read-only reporting services for payroll runs, records, and payslips.
    All monetary aggregations strictly use DecimalField DB arithmetic.
    """

    @staticmethod
    def get_base_records_queryset(*, organization=None):
        queryset = PayrollRecord.objects.select_related(
            "payroll_period",
            "payroll_period__organization",
            "employee",
            "employee__department",
            "employee__designation",
            "employee__branch",
            "employee_salary",
            "employee_salary__salary_structure",
        ).filter(employee__is_deleted=False)

        if organization is not None:
            queryset = queryset.filter(payroll_period__organization=organization)

        return queryset

    @staticmethod
    def get_base_periods_queryset(*, organization=None):
        queryset = PayrollPeriod.objects.select_related(
            "organization",
            "processed_by",
            "approved_by",
        )
        if organization is not None:
            queryset = queryset.filter(organization=organization)
        return queryset

    @classmethod
    def apply_record_filters(
        cls,
        queryset,
        *,
        month=None,
        year=None,
        period_uuid=None,
        employee_uuid=None,
        department_uuid=None,
        branch_uuid=None,
        currency=None,
        payment_status=None,
        period_status=None,
        search=None,
    ):
        if month:
            queryset = queryset.filter(payroll_period__month=month)
        if year:
            queryset = queryset.filter(payroll_period__year=year)
        if period_uuid:
            queryset = queryset.filter(payroll_period__uuid=period_uuid)
        if employee_uuid:
            queryset = queryset.filter(employee__uuid=employee_uuid)
        if department_uuid:
            queryset = queryset.filter(employee__department__uuid=department_uuid)
        if branch_uuid:
            queryset = queryset.filter(employee__branch__uuid=branch_uuid)
        if currency:
            queryset = queryset.filter(currency=currency.upper())
        if payment_status:
            queryset = queryset.filter(payment_status=payment_status)
        if period_status:
            queryset = queryset.filter(payroll_period__status=period_status)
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
    def _filtered_records(cls, *, organization=None, **filters):
        queryset = cls.get_base_records_queryset(organization=organization)
        return cls.apply_record_filters(queryset, **filters)

    @classmethod
    def get_monthly_summary(cls, *, organization=None, **filters):
        queryset = cls._filtered_records(organization=organization, **filters)

        return list(
            queryset.values("currency")
            .annotate(
                record_count=Count("id"),
                paid_count=Count(
                    "id",
                    filter=Q(payment_status=PayrollRecord.PaymentStatus.PAID),
                ),
                pending_count=Count(
                    "id",
                    filter=Q(payment_status=PayrollRecord.PaymentStatus.PENDING),
                ),
                total_basic_salary=_decimal_sum("basic_salary"),
                total_hra=_decimal_sum("hra"),
                total_other_allowances=_decimal_sum("other_allowances"),
                total_gross_salary=_decimal_sum("gross_salary"),
                total_other_deductions=_decimal_sum("other_deductions"),
                total_net_salary=_decimal_sum("net_salary"),
            )
            .order_by("currency")
        )

    @classmethod
    def get_employee_salary_records(cls, *, organization=None, **filters):
        return cls._filtered_records(
            organization=organization,
            **filters,
        ).order_by(
            "-payroll_period__year",
            "-payroll_period__month",
            "employee__employee_code",
        )

    @classmethod
    def get_department_wise_payroll(cls, *, organization=None, **filters):
        queryset = cls._filtered_records(organization=organization, **filters)

        return list(
            queryset.values(
                "employee__department__uuid",
                "employee__department__name",
                "currency",
            )
            .annotate(
                employee_count=Count("id"),
                total_basic_salary=_decimal_sum("basic_salary"),
                total_hra=_decimal_sum("hra"),
                total_other_allowances=_decimal_sum("other_allowances"),
                total_gross_salary=_decimal_sum("gross_salary"),
                total_other_deductions=_decimal_sum("other_deductions"),
                total_net_salary=_decimal_sum("net_salary"),
            )
            .order_by("employee__department__name", "currency")
        )

    @classmethod
    def get_earnings_breakdown(cls, *, organization=None, **filters):
        queryset = cls._filtered_records(organization=organization, **filters)

        return list(
            queryset.values(
                "payroll_period__year",
                "payroll_period__month",
                "currency",
            )
            .annotate(
                employee_count=Count("id"),
                total_basic_salary=_decimal_sum("basic_salary"),
                total_hra=_decimal_sum("hra"),
                total_other_allowances=_decimal_sum("other_allowances"),
                total_gross_salary=_decimal_sum("gross_salary"),
            )
            .order_by(
                "-payroll_period__year",
                "-payroll_period__month",
                "currency",
            )
        )

    @classmethod
    def get_deductions_breakdown(cls, *, organization=None, **filters):
        queryset = cls._filtered_records(organization=organization, **filters)

        return list(
            queryset.values(
                "payroll_period__year",
                "payroll_period__month",
                "currency",
            )
            .annotate(
                employee_count=Count("id"),
                total_gross_salary=_decimal_sum("gross_salary"),
                total_other_deductions=_decimal_sum("other_deductions"),
                total_net_salary=_decimal_sum("net_salary"),
            )
            .order_by(
                "-payroll_period__year",
                "-payroll_period__month",
                "currency",
            )
        )

    @classmethod
    def get_processing_status(cls, *, organization=None, month=None, year=None, period_status=None):
        queryset = cls.get_base_periods_queryset(organization=organization)

        if month:
            queryset = queryset.filter(month=month)
        if year:
            queryset = queryset.filter(year=year)
        if period_status:
            queryset = queryset.filter(status=period_status)

        return queryset.annotate(
            record_count=Count("payroll_records"),
            paid_count=Count(
                "payroll_records",
                filter=Q(
                    payroll_records__payment_status=PayrollRecord.PaymentStatus.PAID
                ),
            ),
            pending_count=Count(
                "payroll_records",
                filter=Q(
                    payroll_records__payment_status=PayrollRecord.PaymentStatus.PENDING
                ),
            ),
            total_gross_salary=_decimal_sum("payroll_records__gross_salary"),
            total_net_salary=_decimal_sum("payroll_records__net_salary"),
        ).order_by("-year", "-month")

    @classmethod
    def get_payroll_history(cls, *, organization=None, year=None, currency=None):
        queryset = cls._filtered_records(
            organization=organization,
            year=year,
            currency=currency,
        )

        return list(
            queryset.values(
                "payroll_period__uuid",
                "payroll_period__year",
                "payroll_period__month",
                "payroll_period__status",
                "currency",
            )
            .annotate(
                employee_count=Count("id"),
                paid_count=Count(
                    "id",
                    filter=Q(payment_status=PayrollRecord.PaymentStatus.PAID),
                ),
                total_gross_salary=_decimal_sum("gross_salary"),
                total_other_deductions=_decimal_sum("other_deductions"),
                total_net_salary=_decimal_sum("net_salary"),
            )
            .order_by(
                "-payroll_period__year",
                "-payroll_period__month",
                "currency",
            )
        )

    @classmethod
    def get_payslips(cls, *, organization=None, **filters):
        queryset = Payslip.objects.select_related(
            "payroll_record",
            "payroll_record__payroll_period",
            "payroll_record__payroll_period__organization",
            "payroll_record__employee",
            "payroll_record__employee__department",
        ).filter(payroll_record__employee__is_deleted=False)

        if organization is not None:
            queryset = queryset.filter(
                payroll_record__payroll_period__organization=organization
            )

        if filters.get("month"):
            queryset = queryset.filter(
                payroll_record__payroll_period__month=filters["month"]
            )
        if filters.get("year"):
            queryset = queryset.filter(
                payroll_record__payroll_period__year=filters["year"]
            )
        if filters.get("period_uuid"):
            queryset = queryset.filter(
                payroll_record__payroll_period__uuid=filters["period_uuid"]
            )
        if filters.get("employee_uuid"):
            queryset = queryset.filter(
                payroll_record__employee__uuid=filters["employee_uuid"]
            )
        if filters.get("department_uuid"):
            queryset = queryset.filter(
                payroll_record__employee__department__uuid=filters["department_uuid"]
            )
        if filters.get("payment_status"):
            queryset = queryset.filter(
                payroll_record__payment_status=filters["payment_status"]
            )
        if filters.get("search"):
            term = filters["search"].strip()
            if term:
                queryset = queryset.filter(
                    Q(payslip_number__icontains=term)
                    | Q(payroll_record__employee__employee_code__icontains=term)
                    | Q(payroll_record__employee__first_name__icontains=term)
                    | Q(payroll_record__employee__last_name__icontains=term)
                )

        return queryset.order_by("-generated_at")

from django.db.models import Count, Q

from apps.employees.models import Employee


class EmployeeReportService:
    """
    Read-only reporting services for employee data.
    All queries exclude soft-deleted employees through Employee.objects.
    """

    @staticmethod
    def get_base_queryset(*, organization=None, user=None):
        queryset = Employee.objects.select_related(
            "organization",
            "branch",
            "department",
            "designation",
            "reporting_manager",
        )

        if organization is not None:
            queryset = queryset.for_organization(organization)

        return queryset

    @classmethod
    def get_summary(cls, *, organization=None):
        queryset = cls.get_base_queryset(organization=organization)

        return queryset.aggregate(
            total_employees=Count("id"),
            active_employees=Count(
                "id",
                filter=Q(
                    is_active=True,
                    employment_status="ACTIVE",
                ),
            ),
            inactive_employees=Count(
                "id",
                filter=Q(is_active=False) | ~Q(employment_status="ACTIVE"),
            ),
        )

    @classmethod
    def get_department_wise_count(cls, *, organization=None):
        queryset = cls.get_base_queryset(organization=organization)

        return (
            queryset.values(
                "department_id",
                "department__uuid",
                "department__name",
            )
            .annotate(employee_count=Count("id"))
            .order_by("department__name")
        )

    @classmethod
    def get_designation_wise_count(cls, *, organization=None):
        queryset = cls.get_base_queryset(organization=organization)

        return (
            queryset.values(
                "designation_id",
                "designation__uuid",
                "designation__name",
            )
            .annotate(employee_count=Count("id"))
            .order_by("designation__name")
        )

    @classmethod
    def get_branch_wise_count(cls, *, organization=None):
        queryset = cls.get_base_queryset(organization=organization)

        return (
            queryset.values(
                "branch__uuid",
                "branch__name",
            )
            .annotate(employee_count=Count("id"))
            .order_by("branch__name")
        )

    @classmethod
    def get_employment_status_count(cls, *, organization=None):
        queryset = cls.get_base_queryset(organization=organization)

        return (
            queryset.values("employment_status")
            .annotate(employee_count=Count("id"))
            .order_by("employment_status")
        )

    @classmethod
    def get_demographics(cls, *, organization=None):
        queryset = cls.get_base_queryset(organization=organization)

        by_gender = list(
            queryset.values("gender")
            .annotate(employee_count=Count("id"))
            .order_by("gender")
        )
        by_employment_type = list(
            queryset.values("employment_type")
            .annotate(employee_count=Count("id"))
            .order_by("employment_type")
        )

        return {
            "by_gender": by_gender,
            "by_employment_type": by_employment_type,
        }

    @classmethod
    def get_new_joiners(
        cls,
        *,
        start_date,
        end_date,
        organization=None,
    ):
        queryset = cls.get_base_queryset(organization=organization)

        return queryset.filter(
            joining_date__gte=start_date,
            joining_date__lte=end_date,
        ).order_by("-joining_date", "employee_code")

    @classmethod
    def get_employee_directory(
        cls,
        *,
        organization=None,
        department_id=None,
        branch_id=None,
        designation_id=None,
        employment_status=None,
        employment_type=None,
        joining_date_from=None,
        joining_date_to=None,
        search=None,
    ):
        queryset = cls.get_base_queryset(organization=organization)

        if department_id:
            queryset = queryset.filter(department__uuid=department_id)

        if branch_id:
            queryset = queryset.filter(branch__uuid=branch_id)

        if designation_id:
            queryset = queryset.filter(designation__uuid=designation_id)

        if employment_status:
            queryset = queryset.filter(employment_status=employment_status)

        if employment_type:
            queryset = queryset.filter(employment_type=employment_type)

        if joining_date_from:
            queryset = queryset.filter(joining_date__gte=joining_date_from)

        if joining_date_to:
            queryset = queryset.filter(joining_date__lte=joining_date_to)

        if search:
            queryset = queryset.search(search)

        return queryset.order_by("employee_code")

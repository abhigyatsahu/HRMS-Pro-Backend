import uuid

from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.utils.response import error_payload
from apps.core.pagination.pagination import StandardPagination
from apps.employees.models import Employee
from apps.organization.models import Organization
from apps.reports.export import build_export_response


ADMIN_REPORT_ROLES = {"SUPER_ADMIN", "ADMIN", "HR_MANAGER"}
TEAM_REPORT_ROLES = {"SUPER_ADMIN", "ADMIN", "HR_MANAGER", "MANAGER"}
ALL_DASHBOARD_ROLES = {"SUPER_ADMIN", "ADMIN", "HR_MANAGER", "MANAGER", "EMPLOYEE"}
EMPLOYEE_REPORT_ROLES = ADMIN_REPORT_ROLES


class ReportScopeMixin:
    """
    Shared role, organization, manager-team, pagination, and export helpers
    for read-only reporting APIs.
    """

    allowed_roles = ADMIN_REPORT_ROLES
    permission_error_message = "You do not have permission to access this report."
    pagination_class = StandardPagination

    def resolve_scope(self, request):
        role = getattr(request.user, "role", None)

        if role not in self.allowed_roles:
            return None, None, Response(
                error_payload(message=self.permission_error_message),
                status=status.HTTP_403_FORBIDDEN,
            )

        if role == "SUPER_ADMIN":
            organization_uuid = request.query_params.get("organization")
            if not organization_uuid:
                return None, None, None

            try:
                parsed_uuid = uuid.UUID(str(organization_uuid))
            except (ValueError, TypeError, AttributeError):
                return None, None, Response(
                    error_payload(message="Invalid organization UUID."),
                    status=status.HTTP_400_BAD_REQUEST,
                )

            organization = Organization.objects.filter(uuid=parsed_uuid).first()
            if organization is None:
                return None, None, Response(
                    error_payload(message="Organization not found."),
                    status=status.HTTP_404_NOT_FOUND,
                )
            return organization, None, None

        organization = getattr(request.user, "organization", None)
        if organization is None:
            return None, None, Response(
                error_payload(
                    message="Your account is not associated with an organization."
                ),
                status=status.HTTP_403_FORBIDDEN,
            )

        manager_employee = None
        if role == "MANAGER":
            manager_employee = Employee.objects.filter(
                user=request.user,
                organization=organization,
            ).first()
            if manager_employee is None:
                return None, None, Response(
                    error_payload(
                        message="Manager is not linked to an employee profile."
                    ),
                    status=status.HTTP_403_FORBIDDEN,
                )

        return organization, manager_employee, None

    def resolve_export_format(self, request):
        export_format = request.query_params.get("export")
        if not export_format:
            return None, None
        normalized = export_format.strip().lower()
        if normalized not in {"csv", "xlsx"}:
            return None, Response(
                error_payload(
                    message="Invalid export format. Supported formats are 'csv' and 'xlsx'."
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )
        return normalized, None

    def paginate_and_respond(self, request, queryset, serializer_class):
        paginator = self.pagination_class()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = serializer_class(page, many=True)
        return paginator.get_paginated_response(serializer.data)

    def handle_export(
        self,
        *,
        export_format,
        filename_prefix,
        headers,
        rows,
        sheet_title="Report",
    ):
        stamp = timezone.localdate().isoformat()
        return build_export_response(
            export_format=export_format,
            filename=f"{filename_prefix}_{stamp}",
            headers=headers,
            rows=rows,
            sheet_title=sheet_title,
        )


class ReportBaseView(ReportScopeMixin, APIView):
    permission_classes = [IsAuthenticated]


class EmployeeReportBaseView(ReportBaseView):
    allowed_roles = EMPLOYEE_REPORT_ROLES
    permission_error_message = "You do not have permission to access employee reports."

    def resolve_organization(self, request):
        organization, _, error_response = self.resolve_scope(request)
        return organization, error_response

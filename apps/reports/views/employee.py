from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import status
from rest_framework.response import Response

from apps.common.utils.response import error_payload, success_payload
from apps.reports.serializers import (
    EmployeeReportFilterSerializer,
    EmployeeReportSerializer,
    NewJoinerReportFilterSerializer,
)
from apps.reports.services import EmployeeReportService
from apps.reports.views.base import EmployeeReportBaseView


EMPLOYEE_EXPORT_HEADERS = [
    "Employee Code",
    "Full Name",
    "Organization",
    "Branch",
    "Department",
    "Designation",
    "Joining Date",
    "Employment Type",
    "Employment Status",
    "Active",
    "Reporting Manager",
]


def _employee_export_rows(queryset):
    for emp in queryset:
        yield [
            emp.employee_code,
            emp.full_name,
            emp.organization.name if emp.organization else "",
            emp.branch.name if emp.branch else "",
            emp.department.name if emp.department else "",
            emp.designation.name if emp.designation else "",
            emp.joining_date,
            emp.employment_type,
            emp.employment_status,
            "Yes" if emp.is_active else "No",
            emp.reporting_manager.full_name if emp.reporting_manager else "",
        ]


class EmployeeReportSummaryView(EmployeeReportBaseView):
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        organization, error_response = self.resolve_organization(request)
        if error_response:
            return error_response

        data = EmployeeReportService.get_summary(organization=organization)
        return Response(
            success_payload(
                message="Employee summary fetched successfully.",
                data=data,
            ),
            status=status.HTTP_200_OK,
        )


class EmployeeDirectoryReportView(EmployeeReportBaseView):
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        organization, error_response = self.resolve_organization(request)
        if error_response:
            return error_response

        export_format, export_err = self.resolve_export_format(request)
        if export_err:
            return export_err

        filter_serializer = EmployeeReportFilterSerializer(data=request.query_params)
        if not filter_serializer.is_valid():
            return Response(
                error_payload(
                    message="Invalid employee report filters.",
                    errors=filter_serializer.errors,
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        queryset = EmployeeReportService.get_employee_directory(
            organization=organization,
            department_id=filter_serializer.validated_data.get("department"),
            branch_id=filter_serializer.validated_data.get("branch"),
            designation_id=filter_serializer.validated_data.get("designation"),
            **{
                key: value
                for key, value in filter_serializer.validated_data.items()
                if key not in {"department", "branch", "designation"}
            },
        )

        if export_format:
            return self.handle_export(
                export_format=export_format,
                filename_prefix="employee_directory",
                headers=EMPLOYEE_EXPORT_HEADERS,
                rows=_employee_export_rows(queryset),
                sheet_title="Employee Directory",
            )

        return self.paginate_and_respond(
            request, queryset, EmployeeReportSerializer
        )


class DepartmentWiseEmployeeReportView(EmployeeReportBaseView):
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        organization, error_response = self.resolve_organization(request)
        if error_response:
            return error_response

        export_format, export_err = self.resolve_export_format(request)
        if export_err:
            return export_err

        data = list(
            EmployeeReportService.get_department_wise_count(
                organization=organization
            )
        )

        if export_format:
            rows = [
                [row["department__name"] or "Unassigned", row["employee_count"]]
                for row in data
            ]
            return self.handle_export(
                export_format=export_format,
                filename_prefix="employees_by_department",
                headers=["Department", "Employee Count"],
                rows=rows,
                sheet_title="By Department",
            )

        return Response(
            success_payload(
                message="Department-wise employee report fetched successfully.",
                data=data,
            ),
            status=status.HTTP_200_OK,
        )


class DesignationWiseEmployeeReportView(EmployeeReportBaseView):
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        organization, error_response = self.resolve_organization(request)
        if error_response:
            return error_response

        export_format, export_err = self.resolve_export_format(request)
        if export_err:
            return export_err

        data = list(
            EmployeeReportService.get_designation_wise_count(
                organization=organization
            )
        )

        if export_format:
            rows = [
                [row["designation__name"] or "Unassigned", row["employee_count"]]
                for row in data
            ]
            return self.handle_export(
                export_format=export_format,
                filename_prefix="employees_by_designation",
                headers=["Designation", "Employee Count"],
                rows=rows,
                sheet_title="By Designation",
            )

        return Response(
            success_payload(
                message="Designation-wise employee report fetched successfully.",
                data=data,
            ),
            status=status.HTTP_200_OK,
        )


class BranchWiseEmployeeReportView(EmployeeReportBaseView):
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        organization, error_response = self.resolve_organization(request)
        if error_response:
            return error_response

        export_format, export_err = self.resolve_export_format(request)
        if export_err:
            return export_err

        data = list(
            EmployeeReportService.get_branch_wise_count(organization=organization)
        )

        if export_format:
            rows = [
                [row["branch__name"] or "Unassigned", row["employee_count"]]
                for row in data
            ]
            return self.handle_export(
                export_format=export_format,
                filename_prefix="employees_by_branch",
                headers=["Branch", "Employee Count"],
                rows=rows,
                sheet_title="By Branch",
            )

        return Response(
            success_payload(
                message="Branch-wise employee report fetched successfully.",
                data=data,
            ),
            status=status.HTTP_200_OK,
        )


class EmploymentStatusReportView(EmployeeReportBaseView):
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        organization, error_response = self.resolve_organization(request)
        if error_response:
            return error_response

        data = list(
            EmployeeReportService.get_employment_status_count(
                organization=organization
            )
        )
        return Response(
            success_payload(
                message="Employment status report fetched successfully.",
                data=data,
            ),
            status=status.HTTP_200_OK,
        )


class EmployeeDemographicsReportView(EmployeeReportBaseView):
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        organization, error_response = self.resolve_organization(request)
        if error_response:
            return error_response

        data = EmployeeReportService.get_demographics(organization=organization)
        return Response(
            success_payload(
                message="Employee demographics report fetched successfully.",
                data=data,
            ),
            status=status.HTTP_200_OK,
        )


class NewJoinerReportView(EmployeeReportBaseView):
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        organization, error_response = self.resolve_organization(request)
        if error_response:
            return error_response

        export_format, export_err = self.resolve_export_format(request)
        if export_err:
            return export_err

        filter_serializer = NewJoinerReportFilterSerializer(data=request.query_params)
        if not filter_serializer.is_valid():
            return Response(
                error_payload(
                    message="Invalid new joiner report filters.",
                    errors=filter_serializer.errors,
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        queryset = EmployeeReportService.get_new_joiners(
            organization=organization,
            **filter_serializer.validated_data,
        )

        if export_format:
            return self.handle_export(
                export_format=export_format,
                filename_prefix="new_joiners_report",
                headers=EMPLOYEE_EXPORT_HEADERS,
                rows=_employee_export_rows(queryset),
                sheet_title="New Joiners",
            )

        return self.paginate_and_respond(
            request, queryset, EmployeeReportSerializer
        )

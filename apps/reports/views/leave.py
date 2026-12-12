from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import status
from rest_framework.response import Response

from apps.common.choices.leave import LeaveStatusChoices
from apps.common.utils.response import error_payload, success_payload
from apps.reports.serializers import (
    LeaveReportFilterSerializer,
    LeaveReportSerializer,
)
from apps.reports.services import LeaveReportService
from apps.reports.views.base import ReportBaseView, TEAM_REPORT_ROLES


LEAVE_EXPORT_HEADERS = [
    "Employee Code",
    "Employee Name",
    "Department",
    "Leave Type",
    "Start Date",
    "End Date",
    "Total Days",
    "Status",
    "Applied At",
    "Reviewed By",
    "Reason",
]


def _leave_export_rows(queryset):
    for lv in queryset:
        yield [
            lv.employee.employee_code,
            lv.employee.full_name,
            lv.employee.department.name if lv.employee.department else "",
            lv.leave_type,
            lv.start_date,
            lv.end_date,
            lv.total_days,
            lv.status,
            lv.applied_at,
            lv.reviewed_by.email if lv.reviewed_by else "",
            lv.reason,
        ]


def _extract_leave_filters(validated_data):
    return {
        "start_date": validated_data.get("start_date"),
        "end_date": validated_data.get("end_date"),
        "year": validated_data.get("year"),
        "month": validated_data.get("month"),
        "employee_uuid": validated_data.get("employee"),
        "department_uuid": validated_data.get("department"),
        "designation_uuid": validated_data.get("designation"),
        "branch_uuid": validated_data.get("branch"),
        "leave_type": validated_data.get("leave_type"),
        "status": validated_data.get("status"),
        "search": validated_data.get("search"),
    }


class LeaveReportBaseView(ReportBaseView):
    allowed_roles = TEAM_REPORT_ROLES
    permission_error_message = (
        "You do not have permission to access leave reports."
    )

    def validate_filters(self, request):
        serializer = LeaveReportFilterSerializer(data=request.query_params)
        if not serializer.is_valid():
            return None, Response(
                error_payload(
                    message="Invalid leave report filters.",
                    errors=serializer.errors,
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )
        return serializer.validated_data, None


class LeaveApplicationReportView(LeaveReportBaseView):
    forced_status = None
    export_prefix = "leave_applications"

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        org, manager_emp, err = self.resolve_scope(request)
        if err:
            return err

        export_format, export_err = self.resolve_export_format(request)
        if export_err:
            return export_err

        validated, filter_err = self.validate_filters(request)
        if filter_err:
            return filter_err

        filters = _extract_leave_filters(validated)
        if self.forced_status is not None:
            filters["status"] = self.forced_status

        queryset = LeaveReportService.get_applications(
            organization=org,
            manager_employee=manager_emp,
            **filters,
        )

        if export_format:
            return self.handle_export(
                export_format=export_format,
                filename_prefix=self.export_prefix,
                headers=LEAVE_EXPORT_HEADERS,
                rows=_leave_export_rows(queryset),
                sheet_title="Leave Applications",
            )

        return self.paginate_and_respond(request, queryset, LeaveReportSerializer)


class ApprovedLeaveReportView(LeaveApplicationReportView):
    forced_status = LeaveStatusChoices.APPROVED
    export_prefix = "approved_leaves"


class PendingLeaveReportView(LeaveApplicationReportView):
    forced_status = LeaveStatusChoices.PENDING
    export_prefix = "pending_leaves"


class RejectedLeaveReportView(LeaveApplicationReportView):
    forced_status = LeaveStatusChoices.REJECTED
    export_prefix = "rejected_leaves"


class EmployeeWiseLeaveReportView(LeaveReportBaseView):
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        org, manager_emp, err = self.resolve_scope(request)
        if err:
            return err

        export_format, export_err = self.resolve_export_format(request)
        if export_err:
            return export_err

        validated, filter_err = self.validate_filters(request)
        if filter_err:
            return filter_err

        data = LeaveReportService.get_employee_wise_report(
            organization=org,
            manager_employee=manager_emp,
            **_extract_leave_filters(validated),
        )

        if export_format:
            rows = [
                [
                    row["employee__employee_code"],
                    row["employee_name"],
                    row["employee__department__name"] or "",
                    row["total_requests"],
                    row["approved_requests"],
                    row["approved_days"],
                    row["pending_requests"],
                    row["rejected_requests"],
                    row["cancelled_requests"],
                ]
                for row in data
            ]
            return self.handle_export(
                export_format=export_format,
                filename_prefix="employee_leave_summary",
                headers=[
                    "Employee Code",
                    "Employee Name",
                    "Department",
                    "Total Requests",
                    "Approved Requests",
                    "Approved Days",
                    "Pending Requests",
                    "Rejected Requests",
                    "Cancelled Requests",
                ],
                rows=rows,
                sheet_title="Employee Leaves",
            )

        return Response(
            success_payload(
                message="Employee-wise leave report fetched successfully.",
                data=data,
            ),
            status=status.HTTP_200_OK,
        )


class DepartmentWiseLeaveReportView(LeaveReportBaseView):
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        org, manager_emp, err = self.resolve_scope(request)
        if err:
            return err

        validated, filter_err = self.validate_filters(request)
        if filter_err:
            return filter_err

        data = LeaveReportService.get_department_wise_report(
            organization=org,
            manager_employee=manager_emp,
            **_extract_leave_filters(validated),
        )
        return Response(
            success_payload(
                message="Department-wise leave report fetched successfully.",
                data=data,
            ),
            status=status.HTTP_200_OK,
        )


class LeaveTypeReportView(LeaveReportBaseView):
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        org, manager_emp, err = self.resolve_scope(request)
        if err:
            return err

        validated, filter_err = self.validate_filters(request)
        if filter_err:
            return filter_err

        data = LeaveReportService.get_leave_type_report(
            organization=org,
            manager_employee=manager_emp,
            **_extract_leave_filters(validated),
        )
        return Response(
            success_payload(
                message="Leave type report fetched successfully.",
                data=data,
            ),
            status=status.HTTP_200_OK,
        )


class LeaveUtilizationReportView(LeaveReportBaseView):
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        org, manager_emp, err = self.resolve_scope(request)
        if err:
            return err

        export_format, export_err = self.resolve_export_format(request)
        if export_err:
            return export_err

        validated, filter_err = self.validate_filters(request)
        if filter_err:
            return filter_err

        data = LeaveReportService.get_utilization_report(
            organization=org,
            manager_employee=manager_emp,
            **_extract_leave_filters(validated),
        )

        if export_format:
            rows = [
                [
                    row["employee__employee_code"],
                    row["employee_name"],
                    row["employee__department__name"] or "",
                    row["leave_type"],
                    row["used_days"],
                    row["pending_days"],
                    row["total_requests"],
                ]
                for row in data
            ]
            return self.handle_export(
                export_format=export_format,
                filename_prefix="leave_utilization",
                headers=[
                    "Employee Code",
                    "Employee Name",
                    "Department",
                    "Leave Type",
                    "Used Days (Approved)",
                    "Pending Days",
                    "Total Requests",
                ],
                rows=rows,
                sheet_title="Leave Utilization",
            )

        return Response(
            success_payload(
                message="Leave utilization report fetched successfully.",
                data=data,
            ),
            status=status.HTTP_200_OK,
        )


class LeaveSummaryReportView(LeaveReportBaseView):
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        org, manager_emp, err = self.resolve_scope(request)
        if err:
            return err

        validated, filter_err = self.validate_filters(request)
        if filter_err:
            return filter_err

        data = LeaveReportService.get_summary(
            organization=org,
            manager_employee=manager_emp,
            **_extract_leave_filters(validated),
        )
        return Response(
            success_payload(
                message="Leave summary report fetched successfully.",
                data=data,
            ),
            status=status.HTTP_200_OK,
        )

from django.utils import timezone
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import status
from rest_framework.response import Response

from apps.common.utils.response import error_payload, success_payload
from apps.reports.serializers import (
    AttendanceMonthlyFilterSerializer,
    AttendanceReportFilterSerializer,
    AttendanceReportSerializer,
)
from apps.reports.services import AttendanceReportService
from apps.reports.views.base import ReportBaseView, TEAM_REPORT_ROLES


ATTENDANCE_EXPORT_HEADERS = [
    "Date",
    "Employee Code",
    "Employee Name",
    "Department",
    "Branch",
    "Shift",
    "Status",
    "Check In",
    "Check Out",
    "Work Hours",
    "Late",
    "Early Checkout",
]


def _attendance_export_rows(queryset):
    for rec in queryset:
        hours = (
            round(rec.work_duration.total_seconds() / 3600, 2)
            if rec.work_duration
            else 0.0
        )
        yield [
            rec.attendance_date,
            rec.employee.employee_code,
            rec.employee.full_name,
            rec.employee.department.name if rec.employee.department else "",
            rec.employee.branch.name if rec.employee.branch else "",
            rec.shift.name if rec.shift else "",
            rec.status,
            rec.check_in,
            rec.check_out,
            hours,
            "Yes" if rec.is_late else "No",
            "Yes" if rec.is_early_checkout else "No",
        ]


def _extract_attendance_filters(validated_data):
    return {
        "start_date": validated_data.get("start_date"),
        "end_date": validated_data.get("end_date"),
        "employee_uuid": validated_data.get("employee"),
        "department_uuid": validated_data.get("department"),
        "designation_uuid": validated_data.get("designation"),
        "branch_uuid": validated_data.get("branch"),
        "shift_uuid": validated_data.get("shift"),
        "status": validated_data.get("status"),
        "search": validated_data.get("search"),
    }


class AttendanceReportBaseView(ReportBaseView):
    allowed_roles = TEAM_REPORT_ROLES
    permission_error_message = (
        "You do not have permission to access attendance reports."
    )

    def validate_filters(self, request, serializer_class=AttendanceReportFilterSerializer):
        serializer = serializer_class(data=request.query_params)
        if not serializer.is_valid():
            return None, Response(
                error_payload(
                    message="Invalid attendance report filters.",
                    errors=serializer.errors,
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )
        return serializer.validated_data, None


class AttendanceSummaryReportView(AttendanceReportBaseView):
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        org, manager_emp, err = self.resolve_scope(request)
        if err:
            return err

        validated, filter_err = self.validate_filters(request)
        if filter_err:
            return filter_err

        data = AttendanceReportService.get_summary(
            organization=org,
            manager_employee=manager_emp,
            **_extract_attendance_filters(validated),
        )
        return Response(
            success_payload(
                message="Attendance summary fetched successfully.",
                data=data,
            ),
            status=status.HTTP_200_OK,
        )


class DailyAttendanceReportView(AttendanceReportBaseView):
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

        target_date = validated.get("date") or timezone.localdate()
        filters = _extract_attendance_filters(validated)
        filters.pop("start_date", None)
        filters.pop("end_date", None)

        queryset = AttendanceReportService.get_daily_records(
            target_date=target_date,
            organization=org,
            manager_employee=manager_emp,
            **filters,
        )

        if export_format:
            return self.handle_export(
                export_format=export_format,
                filename_prefix=f"daily_attendance_{target_date.isoformat()}",
                headers=ATTENDANCE_EXPORT_HEADERS,
                rows=_attendance_export_rows(queryset),
                sheet_title="Daily Attendance",
            )

        return self.paginate_and_respond(
            request, queryset, AttendanceReportSerializer
        )


class MonthlyAttendanceReportView(AttendanceReportBaseView):
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        org, manager_emp, err = self.resolve_scope(request)
        if err:
            return err

        export_format, export_err = self.resolve_export_format(request)
        if export_err:
            return export_err

        validated, filter_err = self.validate_filters(
            request, serializer_class=AttendanceMonthlyFilterSerializer
        )
        if filter_err:
            return filter_err

        month = validated["month"]
        year = validated["year"]
        filters = _extract_attendance_filters(validated)

        data = AttendanceReportService.get_monthly_report(
            month=month,
            year=year,
            organization=org,
            manager_employee=manager_emp,
            **filters,
        )

        if export_format:
            rows = [
                [
                    row["employee__employee_code"],
                    row["employee_name"],
                    row["employee__department__name"] or "",
                    row["present_days"],
                    row["wfh_days"],
                    row["half_days"],
                    row["absent_days"],
                    row["leave_days"],
                    row["late_days"],
                    row["early_checkout_days"],
                    row["total_work_hours"],
                ]
                for row in data
            ]
            return self.handle_export(
                export_format=export_format,
                filename_prefix=f"monthly_attendance_{year}_{month:02d}",
                headers=[
                    "Employee Code",
                    "Employee Name",
                    "Department",
                    "Present",
                    "WFH",
                    "Half Day",
                    "Absent",
                    "On Leave",
                    "Late",
                    "Early Checkout",
                    "Total Hours",
                ],
                rows=rows,
                sheet_title="Monthly Attendance",
            )

        return Response(
            success_payload(
                message="Monthly attendance report fetched successfully.",
                data=data,
            ),
            status=status.HTTP_200_OK,
        )


class EmployeeWiseAttendanceReportView(AttendanceReportBaseView):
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

        data = AttendanceReportService.get_employee_wise_report(
            organization=org,
            manager_employee=manager_emp,
            **_extract_attendance_filters(validated),
        )

        if export_format:
            rows = [
                [
                    row["employee__employee_code"],
                    row["employee_name"],
                    row["employee__department__name"] or "",
                    row["total_records"],
                    row["present_days"],
                    row["absent_days"],
                    row["late_days"],
                    row["early_checkout_days"],
                    row["total_work_hours"],
                ]
                for row in data
            ]
            return self.handle_export(
                export_format=export_format,
                filename_prefix="employee_attendance_summary",
                headers=[
                    "Employee Code",
                    "Employee Name",
                    "Department",
                    "Total Records",
                    "Present",
                    "Absent",
                    "Late",
                    "Early Checkout",
                    "Total Hours",
                ],
                rows=rows,
                sheet_title="Employee Attendance",
            )

        return Response(
            success_payload(
                message="Employee-wise attendance report fetched successfully.",
                data=data,
            ),
            status=status.HTTP_200_OK,
        )


class DepartmentWiseAttendanceReportView(AttendanceReportBaseView):
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        org, manager_emp, err = self.resolve_scope(request)
        if err:
            return err

        validated, filter_err = self.validate_filters(request)
        if filter_err:
            return filter_err

        data = AttendanceReportService.get_department_wise_report(
            organization=org,
            manager_employee=manager_emp,
            **_extract_attendance_filters(validated),
        )
        return Response(
            success_payload(
                message="Department-wise attendance report fetched successfully.",
                data=data,
            ),
            status=status.HTTP_200_OK,
        )


class ShiftWiseAttendanceReportView(AttendanceReportBaseView):
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        org, manager_emp, err = self.resolve_scope(request)
        if err:
            return err

        validated, filter_err = self.validate_filters(request)
        if filter_err:
            return filter_err

        data = AttendanceReportService.get_shift_wise_report(
            organization=org,
            manager_employee=manager_emp,
            **_extract_attendance_filters(validated),
        )
        return Response(
            success_payload(
                message="Shift-wise attendance report fetched successfully.",
                data=data,
            ),
            status=status.HTTP_200_OK,
        )


class _AttendanceRecordReportView(AttendanceReportBaseView):
    report_method = None
    export_prefix = "attendance_report"
    sheet_title = "Attendance"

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

        filters = _extract_attendance_filters(validated)
        kwargs = {
            "organization": org,
            "manager_employee": manager_emp,
            **filters,
        }
        if self.report_method == "get_missing_punches":
            kwargs["missing_type"] = validated.get("missing_type", "any")

        queryset = getattr(AttendanceReportService, self.report_method)(**kwargs)

        if export_format:
            return self.handle_export(
                export_format=export_format,
                filename_prefix=self.export_prefix,
                headers=ATTENDANCE_EXPORT_HEADERS,
                rows=_attendance_export_rows(queryset),
                sheet_title=self.sheet_title,
            )

        return self.paginate_and_respond(
            request, queryset, AttendanceReportSerializer
        )


class PresentAbsentReportView(_AttendanceRecordReportView):
    report_method = "get_present_absent_records"
    export_prefix = "present_absent_report"
    sheet_title = "Present Absent"


class LateArrivalReportView(_AttendanceRecordReportView):
    report_method = "get_late_arrivals"
    export_prefix = "late_arrivals_report"
    sheet_title = "Late Arrivals"


class EarlyCheckoutReportView(_AttendanceRecordReportView):
    report_method = "get_early_checkouts"
    export_prefix = "early_checkouts_report"
    sheet_title = "Early Checkouts"


class MissingPunchReportView(_AttendanceRecordReportView):
    report_method = "get_missing_punches"
    export_prefix = "missing_punches_report"
    sheet_title = "Missing Punches"

from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import status
from rest_framework.response import Response

from apps.common.utils.response import error_payload, success_payload
from apps.reports.serializers import (
    PayrollPeriodReportSerializer,
    PayrollRecordReportSerializer,
    PayrollReportFilterSerializer,
    PayslipReportSerializer,
)
from apps.reports.services import PayrollReportService
from apps.reports.views.base import ADMIN_REPORT_ROLES, ReportBaseView


PAYROLL_RECORD_EXPORT_HEADERS = [
    "Year",
    "Month",
    "Period Status",
    "Employee Code",
    "Employee Name",
    "Department",
    "Currency",
    "Basic Salary",
    "HRA",
    "Other Allowances",
    "Gross Salary",
    "Other Deductions",
    "Net Salary",
    "Payment Status",
    "Paid At",
]


def _payroll_record_export_rows(queryset):
    for rec in queryset:
        yield [
            rec.payroll_period.year,
            rec.payroll_period.month,
            rec.payroll_period.status,
            rec.employee.employee_code,
            rec.employee.full_name,
            rec.employee.department.name if rec.employee.department else "",
            rec.currency,
            rec.basic_salary,
            rec.hra,
            rec.other_allowances,
            rec.gross_salary,
            rec.other_deductions,
            rec.net_salary,
            rec.payment_status,
            rec.paid_at,
        ]


def _extract_payroll_filters(validated_data):
    return {
        "month": validated_data.get("month"),
        "year": validated_data.get("year"),
        "period_uuid": validated_data.get("period"),
        "employee_uuid": validated_data.get("employee"),
        "department_uuid": validated_data.get("department"),
        "branch_uuid": validated_data.get("branch"),
        "currency": validated_data.get("currency"),
        "payment_status": validated_data.get("payment_status"),
        "period_status": validated_data.get("period_status"),
        "search": validated_data.get("search"),
    }


class PayrollReportBaseView(ReportBaseView):
    allowed_roles = ADMIN_REPORT_ROLES
    permission_error_message = (
        "You do not have permission to access payroll reports."
    )

    def validate_filters(self, request):
        serializer = PayrollReportFilterSerializer(data=request.query_params)
        if not serializer.is_valid():
            return None, Response(
                error_payload(
                    message="Invalid payroll report filters.",
                    errors=serializer.errors,
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )
        return serializer.validated_data, None


class MonthlyPayrollSummaryReportView(PayrollReportBaseView):
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        org, _, err = self.resolve_scope(request)
        if err:
            return err

        validated, filter_err = self.validate_filters(request)
        if filter_err:
            return filter_err

        data = PayrollReportService.get_monthly_summary(
            organization=org,
            **_extract_payroll_filters(validated),
        )
        return Response(
            success_payload(
                message="Monthly payroll summary fetched successfully.",
                data=data,
            ),
            status=status.HTTP_200_OK,
        )


class EmployeeWisePayrollReportView(PayrollReportBaseView):
    export_prefix = "employee_salary_report"
    sheet_title = "Employee Salaries"

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        org, _, err = self.resolve_scope(request)
        if err:
            return err

        export_format, export_err = self.resolve_export_format(request)
        if export_err:
            return export_err

        validated, filter_err = self.validate_filters(request)
        if filter_err:
            return filter_err

        queryset = PayrollReportService.get_employee_salary_records(
            organization=org,
            **_extract_payroll_filters(validated),
        )

        if export_format:
            return self.handle_export(
                export_format=export_format,
                filename_prefix=self.export_prefix,
                headers=PAYROLL_RECORD_EXPORT_HEADERS,
                rows=_payroll_record_export_rows(queryset),
                sheet_title=self.sheet_title,
            )

        return self.paginate_and_respond(
            request, queryset, PayrollRecordReportSerializer
        )


class NetSalaryReportView(EmployeeWisePayrollReportView):
    export_prefix = "net_salary_report"
    sheet_title = "Net Salary"


class DepartmentWisePayrollReportView(PayrollReportBaseView):
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        org, _, err = self.resolve_scope(request)
        if err:
            return err

        export_format, export_err = self.resolve_export_format(request)
        if export_err:
            return export_err

        validated, filter_err = self.validate_filters(request)
        if filter_err:
            return filter_err

        data = PayrollReportService.get_department_wise_payroll(
            organization=org,
            **_extract_payroll_filters(validated),
        )

        if export_format:
            rows = [
                [
                    row["employee__department__name"] or "Unassigned",
                    row["currency"],
                    row["employee_count"],
                    row["total_basic_salary"],
                    row["total_hra"],
                    row["total_other_allowances"],
                    row["total_gross_salary"],
                    row["total_other_deductions"],
                    row["total_net_salary"],
                ]
                for row in data
            ]
            return self.handle_export(
                export_format=export_format,
                filename_prefix="department_payroll_report",
                headers=[
                    "Department",
                    "Currency",
                    "Records",
                    "Total Basic",
                    "Total HRA",
                    "Total Allowances",
                    "Total Gross",
                    "Total Deductions",
                    "Total Net",
                ],
                rows=rows,
                sheet_title="Department Payroll",
            )

        return Response(
            success_payload(
                message="Department-wise payroll report fetched successfully.",
                data=data,
            ),
            status=status.HTTP_200_OK,
        )


class PayrollEarningsReportView(PayrollReportBaseView):
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        org, _, err = self.resolve_scope(request)
        if err:
            return err

        validated, filter_err = self.validate_filters(request)
        if filter_err:
            return filter_err

        data = PayrollReportService.get_earnings_breakdown(
            organization=org,
            **_extract_payroll_filters(validated),
        )
        return Response(
            success_payload(
                message="Payroll earnings breakdown fetched successfully.",
                data=data,
            ),
            status=status.HTTP_200_OK,
        )


class PayrollDeductionsReportView(PayrollReportBaseView):
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        org, _, err = self.resolve_scope(request)
        if err:
            return err

        validated, filter_err = self.validate_filters(request)
        if filter_err:
            return filter_err

        data = PayrollReportService.get_deductions_breakdown(
            organization=org,
            **_extract_payroll_filters(validated),
        )
        return Response(
            success_payload(
                message="Payroll deductions breakdown fetched successfully.",
                data=data,
            ),
            status=status.HTTP_200_OK,
        )


class PayrollProcessingStatusReportView(PayrollReportBaseView):
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        org, _, err = self.resolve_scope(request)
        if err:
            return err

        validated, filter_err = self.validate_filters(request)
        if filter_err:
            return filter_err

        queryset = PayrollReportService.get_processing_status(
            organization=org,
            month=validated.get("month"),
            year=validated.get("year"),
            period_status=validated.get("period_status"),
        )
        return self.paginate_and_respond(
            request, queryset, PayrollPeriodReportSerializer
        )


class PayrollHistoryReportView(PayrollReportBaseView):
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        org, _, err = self.resolve_scope(request)
        if err:
            return err

        validated, filter_err = self.validate_filters(request)
        if filter_err:
            return filter_err

        data = PayrollReportService.get_payroll_history(
            organization=org,
            year=validated.get("year"),
            currency=validated.get("currency"),
        )
        return Response(
            success_payload(
                message="Payroll history fetched successfully.",
                data=data,
            ),
            status=status.HTTP_200_OK,
        )


class PayslipReportView(PayrollReportBaseView):
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        org, _, err = self.resolve_scope(request)
        if err:
            return err

        export_format, export_err = self.resolve_export_format(request)
        if export_err:
            return export_err

        validated, filter_err = self.validate_filters(request)
        if filter_err:
            return filter_err

        queryset = PayrollReportService.get_payslips(
            organization=org,
            **_extract_payroll_filters(validated),
        )

        if export_format:
            rows = [
                [
                    slip.payslip_number,
                    slip.payroll_record.employee.employee_code,
                    slip.payroll_record.employee.full_name,
                    slip.payroll_record.payroll_period.year,
                    slip.payroll_record.payroll_period.month,
                    slip.payroll_record.currency,
                    slip.payroll_record.gross_salary,
                    slip.payroll_record.net_salary,
                    slip.payroll_record.payment_status,
                    slip.generated_at,
                ]
                for slip in queryset
            ]
            return self.handle_export(
                export_format=export_format,
                filename_prefix="payslips_report",
                headers=[
                    "Payslip Number",
                    "Employee Code",
                    "Employee Name",
                    "Year",
                    "Month",
                    "Currency",
                    "Gross Salary",
                    "Net Salary",
                    "Payment Status",
                    "Generated At",
                ],
                rows=rows,
                sheet_title="Payslips",
            )

        return self.paginate_and_respond(
            request, queryset, PayslipReportSerializer
        )

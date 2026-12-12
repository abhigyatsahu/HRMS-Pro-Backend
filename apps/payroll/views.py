import uuid as uuid_lib

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.http import HttpResponse
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.auditlogs.services import AuditService
from apps.common.utils.response import error_payload, success_payload
from apps.core.pagination.pagination import StandardPagination
from apps.employees.models import Employee
from apps.payroll.models import (
    EmployeeSalary,
    PayrollPeriod,
    PayrollRecord,
    Payslip,
    SalaryStructure,
)
from apps.payroll.pdf import generate_payslip_pdf_bytes
from apps.payroll.serializers import (
    EmployeeSalarySerializer,
    PayrollPeriodSerializer,
    PayrollRecordSerializer,
    PayslipSerializer,
    SalaryStructureSerializer,
)
from apps.payroll.services import PayrollService


PAYROLL_MANAGER_ROLES = {"SUPER_ADMIN", "ADMIN", "HR_MANAGER"}
PAYROLL_READ_ROLES = PAYROLL_MANAGER_ROLES | {"MANAGER", "EMPLOYEE"}
SELF_PAYROLL_ROLES = {"MANAGER", "EMPLOYEE"}
MONETARY_STRUCTURE_FIELDS = {
    "basic_salary",
    "hra",
    "other_allowances",
    "other_deductions",
    "currency",
}


def get_employee_profile(user):
    """Return the employee profile linked to a user, if available."""
    employee = getattr(user, "employee_profile", None)
    if employee is None:
        employee = Employee.objects.filter(user=user).first()
    return employee


def has_payroll_read_access(user):
    return user.role in PAYROLL_READ_ROLES


def has_payroll_manage_access(user):
    return user.role in PAYROLL_MANAGER_ROLES


def organization_access_error(user):
    if user.role != "SUPER_ADMIN" and not user.organization_id:
        return Response(
            error_payload(
                message="User is not associated with an organization."
            ),
            status=status.HTTP_403_FORBIDDEN,
        )
    return None


def apply_organization_scope(queryset, user, lookup):
    if user.role == "SUPER_ADMIN":
        return queryset
    if not user.organization_id:
        return queryset.none()
    return queryset.filter(**{lookup: user.organization_id})


def validation_error_response(exc):
    if hasattr(exc, "message_dict"):
        errors = exc.message_dict
        message = "Validation failed."
    elif hasattr(exc, "messages"):
        errors = {"detail": exc.messages}
        message = "Validation failed."
    else:
        errors = None
        message = str(exc)

    return Response(
        error_payload(message=message, errors=errors),
        status=status.HTTP_400_BAD_REQUEST,
    )


def permission_denied_response(
    message="You do not have permission to perform this action.",
):
    return Response(
        error_payload(message=message),
        status=status.HTTP_403_FORBIDDEN,
    )


def parse_uuid_param(value, field_name):
    if not value:
        return None, None
    try:
        return uuid_lib.UUID(str(value)), None
    except (ValueError, TypeError, AttributeError):
        return None, Response(
            error_payload(message=f"Invalid {field_name} UUID."),
            status=status.HTTP_400_BAD_REQUEST,
        )


def parse_int_param(value, field_name, min_val=None, max_val=None):
    if value is None or value == "":
        return None, None
    try:
        parsed = int(value)
    except (ValueError, TypeError):
        return None, Response(
            error_payload(message=f"Invalid {field_name} parameter."),
            status=status.HTTP_400_BAD_REQUEST,
        )
    if (min_val is not None and parsed < min_val) or (
        max_val is not None and parsed > max_val
    ):
        return None, Response(
            error_payload(message=f"Invalid {field_name} parameter."),
            status=status.HTTP_400_BAD_REQUEST,
        )
    return parsed, None


def parse_bool_param(value, field_name):
    if value is None or value == "":
        return None, None
    lowered = str(value).strip().lower()
    if lowered in {"true", "1", "yes"}:
        return True, None
    if lowered in {"false", "0", "no"}:
        return False, None
    return None, Response(
        error_payload(message=f"Invalid boolean value for {field_name}."),
        status=status.HTTP_400_BAD_REQUEST,
    )


class SalaryStructureListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: SalaryStructureSerializer(many=True)})
    def get(self, request):
        if not has_payroll_manage_access(request.user):
            return permission_denied_response()

        queryset = SalaryStructure.objects.select_related("organization")
        queryset = apply_organization_scope(
            queryset,
            request.user,
            "organization_id",
        )

        currency = request.query_params.get("currency")
        is_active, bool_err = parse_bool_param(
            request.query_params.get("is_active"), "is_active"
        )
        if bool_err:
            return bool_err
        search = request.query_params.get("search")

        if currency:
            queryset = queryset.filter(currency=currency.upper())
        if is_active is not None:
            queryset = queryset.filter(is_active=is_active)
        if search:
            queryset = queryset.filter(name__icontains=search)

        queryset = queryset.order_by("name", "currency")

        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = SalaryStructureSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)

    @extend_schema(
        request=SalaryStructureSerializer,
        responses={201: SalaryStructureSerializer},
    )
    def post(self, request):
        if not has_payroll_manage_access(request.user):
            return permission_denied_response()

        access_error = organization_access_error(request.user)
        if access_error:
            return access_error

        request_data = request.data.copy()
        if request.user.role != "SUPER_ADMIN":
            request_data["organization"] = str(request.user.organization.uuid)

        serializer = SalaryStructureSerializer(data=request_data)
        if not serializer.is_valid():
            return Response(
                error_payload(
                    message="Validation failed.",
                    errors=serializer.errors,
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        validated_data = dict(serializer.validated_data)
        if request.user.role != "SUPER_ADMIN":
            validated_data["organization"] = request.user.organization
        elif not validated_data.get("organization"):
            return Response(
                error_payload(
                    message="Organization is required.",
                    errors={"organization": ["This field is required."]},
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            salary_structure = PayrollService.create_salary_structure(
                validated_data=validated_data
            )
        except (DjangoValidationError, IntegrityError) as exc:
            if isinstance(exc, DjangoValidationError):
                return validation_error_response(exc)
            return Response(
                error_payload(
                    message="A salary structure with these details already exists."
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            success_payload(
                message="Salary structure created successfully.",
                data=SalaryStructureSerializer(salary_structure).data,
            ),
            status=status.HTTP_201_CREATED,
        )


class SalaryStructureDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get_object(self, uuid, user):
        queryset = SalaryStructure.objects.select_related("organization")
        queryset = apply_organization_scope(queryset, user, "organization_id")
        return queryset.filter(uuid=uuid).first()

    @extend_schema(responses={200: SalaryStructureSerializer})
    def get(self, request, uuid):
        if not has_payroll_manage_access(request.user):
            return permission_denied_response()

        salary_structure = self.get_object(uuid, request.user)
        if salary_structure is None:
            return Response(
                error_payload(message="Salary structure not found."),
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(
            success_payload(
                message="Salary structure fetched successfully.",
                data=SalaryStructureSerializer(salary_structure).data,
            ),
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        request=SalaryStructureSerializer,
        responses={200: SalaryStructureSerializer},
    )
    def put(self, request, uuid):
        return self.update(request, uuid, partial=False)

    @extend_schema(
        request=SalaryStructureSerializer,
        responses={200: SalaryStructureSerializer},
    )
    def patch(self, request, uuid):
        return self.update(request, uuid, partial=True)

    def update(self, request, uuid, partial):
        if not has_payroll_manage_access(request.user):
            return permission_denied_response()

        salary_structure = self.get_object(uuid, request.user)
        if salary_structure is None:
            return Response(
                error_payload(message="Salary structure not found."),
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = SalaryStructureSerializer(
            salary_structure,
            data=request.data,
            partial=partial,
        )
        if not serializer.is_valid():
            return Response(
                error_payload(
                    message="Validation failed.",
                    errors=serializer.errors,
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        if (
            "organization" in serializer.validated_data
            and serializer.validated_data["organization"].pk
            != salary_structure.organization_id
        ):
            return Response(
                error_payload(
                    message="A salary structure cannot be moved to another organization."
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        monetary_changed = any(
            field in serializer.validated_data
            and serializer.validated_data[field] != getattr(salary_structure, field)
            for field in MONETARY_STRUCTURE_FIELDS
        )
        if (
            monetary_changed
            and EmployeeSalary.objects.filter(
                salary_structure=salary_structure,
                is_active=True,
            ).exists()
        ):
            return Response(
                error_payload(
                    message=(
                        "Cannot modify monetary fields of a salary structure with active "
                        "employee assignments. Create a new salary structure and revise salaries instead."
                    )
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            salary_structure = serializer.save()
        except IntegrityError:
            return Response(
                error_payload(
                    message="A salary structure with these details already exists."
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            success_payload(
                message="Salary structure updated successfully.",
                data=SalaryStructureSerializer(salary_structure).data,
            ),
            status=status.HTTP_200_OK,
        )


class EmployeeSalaryListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: EmployeeSalarySerializer(many=True)})
    def get(self, request):
        if not has_payroll_read_access(request.user):
            return permission_denied_response()

        queryset = EmployeeSalary.objects.select_related(
            "employee",
            "employee__organization",
            "salary_structure",
        ).filter(employee__is_deleted=False)

        if request.user.role in SELF_PAYROLL_ROLES:
            employee = get_employee_profile(request.user)
            if employee is None:
                return permission_denied_response(
                    "Your user account is not linked to an employee profile."
                )
            queryset = queryset.filter(employee=employee)
        else:
            access_error = organization_access_error(request.user)
            if access_error:
                return access_error
            queryset = apply_organization_scope(
                queryset,
                request.user,
                "employee__organization_id",
            )

        employee_uuid, uuid_err = parse_uuid_param(
            request.query_params.get("employee"), "employee"
        )
        if uuid_err:
            return uuid_err

        active, bool_err = parse_bool_param(
            request.query_params.get("is_active"), "is_active"
        )
        if bool_err:
            return bool_err

        if employee_uuid:
            queryset = queryset.filter(employee__uuid=employee_uuid)
        if active is not None:
            queryset = queryset.filter(is_active=active)

        queryset = queryset.order_by(
            "-effective_from",
            "employee__employee_code",
        )

        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = EmployeeSalarySerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)

    @extend_schema(
        request=EmployeeSalarySerializer,
        responses={201: EmployeeSalarySerializer},
    )
    def post(self, request):
        if not has_payroll_manage_access(request.user):
            return permission_denied_response()

        access_error = organization_access_error(request.user)
        if access_error:
            return access_error

        serializer = EmployeeSalarySerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                error_payload(
                    message="Validation failed.",
                    errors=serializer.errors,
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        employee = serializer.validated_data["employee"]
        salary_structure = serializer.validated_data["salary_structure"]

        if (
            request.user.role != "SUPER_ADMIN"
            and employee.organization_id != request.user.organization_id
        ):
            return permission_denied_response(
                "You do not have access to this employee."
            )

        try:
            assignment = PayrollService.assign_salary(
                employee=employee,
                salary_structure=salary_structure,
                effective_from=serializer.validated_data["effective_from"],
            )
        except (DjangoValidationError, IntegrityError) as exc:
            if isinstance(exc, DjangoValidationError):
                return validation_error_response(exc)
            return Response(
                error_payload(
                    message="An active salary assignment already exists for this employee."
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            success_payload(
                message="Employee salary assigned successfully.",
                data=EmployeeSalarySerializer(assignment).data,
            ),
            status=status.HTTP_201_CREATED,
        )


class EmployeeSalaryRevisionView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=EmployeeSalarySerializer,
        responses={200: EmployeeSalarySerializer},
    )
    def post(self, request):
        if not has_payroll_manage_access(request.user):
            return permission_denied_response()

        access_error = organization_access_error(request.user)
        if access_error:
            return access_error

        serializer = EmployeeSalarySerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                error_payload(
                    message="Validation failed.",
                    errors=serializer.errors,
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        employee = serializer.validated_data["employee"]
        salary_structure = serializer.validated_data["salary_structure"]

        if (
            request.user.role != "SUPER_ADMIN"
            and employee.organization_id != request.user.organization_id
        ):
            return permission_denied_response(
                "You do not have access to this employee."
            )

        try:
            assignment = PayrollService.revise_salary(
                employee=employee,
                salary_structure=salary_structure,
                effective_from=serializer.validated_data["effective_from"],
            )
        except (DjangoValidationError, IntegrityError) as exc:
            if isinstance(exc, DjangoValidationError):
                return validation_error_response(exc)
            return Response(
                error_payload(
                    message="Unable to revise employee salary due to conflicting assignment."
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            success_payload(
                message="Employee salary revised successfully.",
                data=EmployeeSalarySerializer(assignment).data,
            ),
            status=status.HTTP_200_OK,
        )


class PayrollPeriodListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: PayrollPeriodSerializer(many=True)})
    def get(self, request):
        if not has_payroll_manage_access(request.user):
            return permission_denied_response(
                "You do not have permission to access payroll periods."
            )

        access_error = organization_access_error(request.user)
        if access_error:
            return access_error

        queryset = PayrollPeriod.objects.select_related(
            "organization",
            "processed_by",
            "approved_by",
        )
        queryset = apply_organization_scope(
            queryset,
            request.user,
            "organization_id",
        )

        month, month_err = parse_int_param(
            request.query_params.get("month"), "month", 1, 12
        )
        if month_err:
            return month_err

        year, year_err = parse_int_param(
            request.query_params.get("year"), "year", 2000, 9999
        )
        if year_err:
            return year_err

        payroll_status = request.query_params.get("status")

        if month:
            queryset = queryset.filter(month=month)
        if year:
            queryset = queryset.filter(year=year)
        if payroll_status:
            queryset = queryset.filter(status=payroll_status)

        queryset = queryset.order_by("-year", "-month")

        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = PayrollPeriodSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)

    @extend_schema(
        request=PayrollPeriodSerializer,
        responses={201: PayrollPeriodSerializer},
    )
    def post(self, request):
        if not has_payroll_manage_access(request.user):
            return permission_denied_response()

        access_error = organization_access_error(request.user)
        if access_error:
            return access_error

        request_data = request.data.copy()
        if request.user.role != "SUPER_ADMIN":
            request_data["organization"] = str(request.user.organization.uuid)

        serializer = PayrollPeriodSerializer(data=request_data)
        if not serializer.is_valid():
            return Response(
                error_payload(
                    message="Validation failed.",
                    errors=serializer.errors,
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        validated_data = serializer.validated_data
        if request.user.role == "SUPER_ADMIN":
            organization = validated_data.get("organization")
            if organization is None:
                return Response(
                    error_payload(
                        message="Organization is required.",
                        errors={"organization": ["This field is required."]},
                    ),
                    status=status.HTTP_400_BAD_REQUEST,
                )
        else:
            organization = request.user.organization

        try:
            payroll_period = PayrollService.create_payroll_period(
                organization=organization,
                month=validated_data["month"],
                year=validated_data["year"],
            )
        except (DjangoValidationError, IntegrityError) as exc:
            if isinstance(exc, DjangoValidationError):
                return validation_error_response(exc)
            return Response(
                error_payload(
                    message="A payroll period already exists for this organization and month."
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            success_payload(
                message="Payroll period created successfully.",
                data=PayrollPeriodSerializer(payroll_period).data,
            ),
            status=status.HTTP_201_CREATED,
        )


class PayrollPeriodDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: PayrollPeriodSerializer})
    def get(self, request, uuid):
        if not has_payroll_manage_access(request.user):
            return permission_denied_response(
                "You do not have permission to access payroll periods."
            )

        access_error = organization_access_error(request.user)
        if access_error:
            return access_error

        queryset = PayrollPeriod.objects.select_related(
            "organization",
            "processed_by",
            "approved_by",
        )
        queryset = apply_organization_scope(
            queryset, request.user, "organization_id"
        )
        period = queryset.filter(uuid=uuid).first()
        if period is None:
            return Response(
                error_payload(message="Payroll period not found."),
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(
            success_payload(
                message="Payroll period fetched successfully.",
                data=PayrollPeriodSerializer(period).data,
            ),
            status=status.HTTP_200_OK,
        )


class PayrollPeriodActionView(APIView):
    permission_classes = [IsAuthenticated]
    action_name = None

    def get_period(self, uuid, user):
        queryset = PayrollPeriod.objects.select_related("organization")
        queryset = apply_organization_scope(
            queryset,
            user,
            "organization_id",
        )
        return queryset.filter(uuid=uuid).first()

    @extend_schema(request=None, responses={200: OpenApiTypes.OBJECT})
    def post(self, request, uuid):
        if not has_payroll_manage_access(request.user):
            return permission_denied_response()

        access_error = organization_access_error(request.user)
        if access_error:
            return access_error

        payroll_period = self.get_period(uuid, request.user)
        if payroll_period is None:
            return Response(
                error_payload(message="Payroll period not found."),
                status=status.HTTP_404_NOT_FOUND,
            )

        action = self.action_name
        try:
            if action == "calculate":
                records = PayrollService.calculate_payroll(
                    payroll_period=payroll_period,
                    processed_by=request.user,
                )
                data = PayrollRecordSerializer(records, many=True).data
                message = "Payroll calculated successfully."

            elif action == "recalculate":
                records = PayrollService.recalculate_payroll(
                    payroll_period=payroll_period,
                    processed_by=request.user,
                )
                data = PayrollRecordSerializer(records, many=True).data
                message = "Payroll recalculated successfully."

            elif action == "approve":
                payroll_period = PayrollService.approve_payroll(
                    payroll_period=payroll_period,
                    approved_by=request.user,
                )
                AuditService.log(
                    action="PAYROLL_APPROVED",
                    resource_type="PayrollPeriod",
                    resource_uuid=payroll_period.uuid,
                    actor=request.user,
                    organization=payroll_period.organization,
                    details={"month": payroll_period.month, "year": payroll_period.year},
                    request=request,
                )
                data = PayrollPeriodSerializer(payroll_period).data
                message = "Payroll approved successfully."

            elif action == "cancel":
                payroll_period = PayrollService.cancel_payroll(
                    payroll_period=payroll_period,
                )
                AuditService.log(
                    action="PAYROLL_CANCELLED",
                    resource_type="PayrollPeriod",
                    resource_uuid=payroll_period.uuid,
                    actor=request.user,
                    organization=payroll_period.organization,
                    details={"month": payroll_period.month, "year": payroll_period.year},
                    request=request,
                )
                data = PayrollPeriodSerializer(payroll_period).data
                message = "Payroll period cancelled successfully."

            else:
                payroll_period = PayrollService.mark_as_paid(
                    payroll_period=payroll_period,
                )
                AuditService.log(
                    action="PAYROLL_PAID",
                    resource_type="PayrollPeriod",
                    resource_uuid=payroll_period.uuid,
                    actor=request.user,
                    organization=payroll_period.organization,
                    details={"month": payroll_period.month, "year": payroll_period.year},
                    request=request,
                )
                data = PayrollPeriodSerializer(payroll_period).data
                message = "Payroll marked as paid successfully."

        except DjangoValidationError as exc:
            return validation_error_response(exc)

        return Response(
            success_payload(message=message, data=data),
            status=status.HTTP_200_OK,
        )


class PayrollCalculateView(PayrollPeriodActionView):
    action_name = "calculate"


class PayrollRecalculateView(PayrollPeriodActionView):
    action_name = "recalculate"


class PayrollApproveView(PayrollPeriodActionView):
    action_name = "approve"


class PayrollMarkPaidView(PayrollPeriodActionView):
    action_name = "mark_paid"


class PayrollCancelView(PayrollPeriodActionView):
    action_name = "cancel"


class PayrollRecordListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: PayrollRecordSerializer(many=True)})
    def get(self, request):
        if not has_payroll_read_access(request.user):
            return permission_denied_response()

        queryset = PayrollRecord.objects.select_related(
            "employee",
            "employee__organization",
            "payroll_period",
            "employee_salary",
            "payslip",
        ).filter(employee__is_deleted=False)

        if request.user.role in SELF_PAYROLL_ROLES:
            employee = get_employee_profile(request.user)
            if employee is None:
                return permission_denied_response(
                    "Your user account is not linked to an employee profile."
                )
            queryset = queryset.filter(employee=employee)
        else:
            access_error = organization_access_error(request.user)
            if access_error:
                return access_error
            queryset = apply_organization_scope(
                queryset,
                request.user,
                "employee__organization_id",
            )

        period_uuid, period_err = parse_uuid_param(
            request.query_params.get("period"), "period"
        )
        if period_err:
            return period_err

        employee_uuid, emp_err = parse_uuid_param(
            request.query_params.get("employee"), "employee"
        )
        if emp_err:
            return emp_err

        payment_status = request.query_params.get("payment_status")
        currency = request.query_params.get("currency")

        if period_uuid:
            queryset = queryset.filter(payroll_period__uuid=period_uuid)
        if employee_uuid:
            queryset = queryset.filter(employee__uuid=employee_uuid)
        if payment_status:
            queryset = queryset.filter(payment_status=payment_status)
        if currency:
            queryset = queryset.filter(currency=currency.upper())

        queryset = queryset.order_by(
            "-payroll_period__year",
            "-payroll_period__month",
            "employee__employee_code",
        )

        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = PayrollRecordSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)


class PayrollRecordDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: PayrollRecordSerializer})
    def get(self, request, uuid):
        if not has_payroll_read_access(request.user):
            return permission_denied_response()

        queryset = PayrollRecord.objects.select_related(
            "employee",
            "employee__organization",
            "payroll_period",
            "employee_salary",
            "payslip",
        ).filter(employee__is_deleted=False)

        if request.user.role in SELF_PAYROLL_ROLES:
            employee = get_employee_profile(request.user)
            if employee is None:
                return permission_denied_response(
                    "Your user account is not linked to an employee profile."
                )
            queryset = queryset.filter(employee=employee)
        else:
            access_error = organization_access_error(request.user)
            if access_error:
                return access_error
            queryset = apply_organization_scope(
                queryset,
                request.user,
                "employee__organization_id",
            )

        record = queryset.filter(uuid=uuid).first()
        if record is None:
            return Response(
                error_payload(message="Payroll record not found."),
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(
            success_payload(
                message="Payroll record fetched successfully.",
                data=PayrollRecordSerializer(record).data,
            ),
            status=status.HTTP_200_OK,
        )


class PayslipListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: PayslipSerializer(many=True)})
    def get(self, request):
        if not has_payroll_read_access(request.user):
            return permission_denied_response()

        queryset = Payslip.objects.select_related(
            "payroll_record",
            "payroll_record__employee",
            "payroll_record__employee__organization",
            "payroll_record__payroll_period",
        ).filter(payroll_record__employee__is_deleted=False)

        if request.user.role in SELF_PAYROLL_ROLES:
            employee = get_employee_profile(request.user)
            if employee is None:
                return permission_denied_response(
                    "Your user account is not linked to an employee profile."
                )
            queryset = queryset.filter(payroll_record__employee=employee)
        else:
            access_error = organization_access_error(request.user)
            if access_error:
                return access_error
            queryset = apply_organization_scope(
                queryset,
                request.user,
                "payroll_record__employee__organization_id",
            )

        period_uuid, period_err = parse_uuid_param(
            request.query_params.get("period"), "period"
        )
        if period_err:
            return period_err
        if period_uuid:
            queryset = queryset.filter(
                payroll_record__payroll_period__uuid=period_uuid
            )

        queryset = queryset.order_by("-generated_at")

        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = PayslipSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)


class _PayslipScopedMixin:
    def get_scoped_payslip(self, request, uuid):
        if not has_payroll_read_access(request.user):
            return None, permission_denied_response()

        queryset = Payslip.objects.select_related(
            "payroll_record",
            "payroll_record__employee",
            "payroll_record__employee__department",
            "payroll_record__employee__designation",
            "payroll_record__employee__organization",
            "payroll_record__payroll_period",
            "payroll_record__payroll_period__organization",
        ).filter(payroll_record__employee__is_deleted=False)

        if request.user.role in SELF_PAYROLL_ROLES:
            employee = get_employee_profile(request.user)
            if employee is None:
                return None, permission_denied_response(
                    "Your user account is not linked to an employee profile."
                )
            queryset = queryset.filter(payroll_record__employee=employee)
        else:
            access_error = organization_access_error(request.user)
            if access_error:
                return None, access_error
            queryset = apply_organization_scope(
                queryset,
                request.user,
                "payroll_record__employee__organization_id",
            )

        payslip = queryset.filter(uuid=uuid).first()
        if payslip is None:
            return None, Response(
                error_payload(message="Payslip not found."),
                status=status.HTTP_404_NOT_FOUND,
            )
        return payslip, None


class PayslipDetailView(_PayslipScopedMixin, APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: PayslipSerializer})
    def get(self, request, uuid):
        payslip, err = self.get_scoped_payslip(request, uuid)
        if err:
            return err

        return Response(
            success_payload(
                message="Payslip fetched successfully.",
                data=PayslipSerializer(payslip).data,
            ),
            status=status.HTTP_200_OK,
        )


class PayslipDownloadView(_PayslipScopedMixin, APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: OpenApiTypes.BINARY})
    def get(self, request, uuid):
        payslip, err = self.get_scoped_payslip(request, uuid)
        if err:
            return err

        pdf_bytes = generate_payslip_pdf_bytes(payslip)
        response = HttpResponse(pdf_bytes, content_type="application/pdf")
        response["Content-Disposition"] = (
            f'attachment; filename="{payslip.payslip_number}.pdf"'
        )
        return response


class GeneratePayslipView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses={201: PayslipSerializer})
    def post(self, request, uuid):
        if not has_payroll_manage_access(request.user):
            return permission_denied_response()

        access_error = organization_access_error(request.user)
        if access_error:
            return access_error

        queryset = PayrollRecord.objects.select_related(
            "employee",
            "employee__organization",
            "payroll_period",
        )
        queryset = apply_organization_scope(
            queryset,
            request.user,
            "employee__organization_id",
        )

        payroll_record = queryset.filter(uuid=uuid).first()
        if payroll_record is None:
            return Response(
                error_payload(message="Payroll record not found."),
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            payslip = PayrollService.generate_payslip(
                payroll_record=payroll_record,
            )
        except DjangoValidationError as exc:
            return validation_error_response(exc)

        return Response(
            success_payload(
                message="Payslip generated successfully.",
                data=PayslipSerializer(payslip).data,
            ),
            status=status.HTTP_201_CREATED,
        )

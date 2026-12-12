import uuid as uuid_lib

from django.db.models import Q
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.auditlogs.services import AuditService
from apps.common.permissions import RolePermission
from apps.common.utils import (
    enforce_organization_write_scope,
    scope_queryset_to_organization,
)
from apps.common.utils.response import error_payload, success_payload
from apps.core.pagination.pagination import StandardPagination
from apps.employees.models import Employee
from apps.employees.serializers import (
    EmployeeCreateSerializer,
    EmployeeSerializer,
    EmployeeUpdateSerializer,
)
from apps.employees.services import EmployeeService


class EmployeeReadPermission(RolePermission):
    allowed_roles = {
        User.Role.SUPER_ADMIN,
        User.Role.ADMIN,
        User.Role.HR_MANAGER,
        User.Role.MANAGER,
        User.Role.EMPLOYEE,
    }


class EmployeeManagePermission(RolePermission):
    allowed_roles = {
        User.Role.SUPER_ADMIN,
        User.Role.ADMIN,
        User.Role.HR_MANAGER,
    }


def _scope_employee_queryset(queryset, user):
    scoped = scope_queryset_to_organization(
        queryset,
        user,
        lookup="organization_id",
    )
    role = getattr(user, "role", None)
    if role == User.Role.MANAGER:
        return scoped.filter(Q(user=user) | Q(reporting_manager__user=user))
    if role == User.Role.EMPLOYEE:
        return scoped.filter(user=user)
    return scoped


def _parse_uuid_param(value, field_name):
    try:
        return uuid_lib.UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        raise ValidationError({field_name: f"Invalid UUID for '{field_name}'."})


def _parse_bool_param(value, field_name):
    normalized = str(value).strip().lower()
    if normalized in ("true", "1", "yes"):
        return True
    if normalized in ("false", "0", "no"):
        return False
    raise ValidationError({field_name: f"Invalid boolean value for '{field_name}'."})


class EmployeeListCreateView(APIView):
    """
    List and create employees.
    """

    pagination_class = StandardPagination

    def get_permissions(self):
        if self.request.method == "GET":
            return [EmployeeReadPermission()]
        return [EmployeeManagePermission()]

    def get_queryset(self):
        queryset = _scope_employee_queryset(
            Employee.objects.select_related(
                "user",
                "organization",
                "branch",
                "department",
                "designation",
                "reporting_manager",
            ).order_by("employee_code"),
            self.request.user,
        )

        request = self.request

        search = request.query_params.get("search")
        if search:
            queryset = queryset.search(search)

        organization = request.query_params.get("organization")
        if organization:
            queryset = queryset.filter(
                organization__uuid=_parse_uuid_param(organization, "organization")
            )

        branch = request.query_params.get("branch")
        if branch:
            queryset = queryset.filter(
                branch__uuid=_parse_uuid_param(branch, "branch")
            )

        department = request.query_params.get("department")
        if department:
            queryset = queryset.filter(
                department__uuid=_parse_uuid_param(department, "department")
            )

        designation = request.query_params.get("designation")
        if designation:
            queryset = queryset.filter(
                designation__uuid=_parse_uuid_param(designation, "designation")
            )

        employment_status = request.query_params.get("employment_status")
        if employment_status:
            queryset = queryset.filter(employment_status=employment_status)

        employment_type = request.query_params.get("employment_type")
        if employment_type:
            queryset = queryset.filter(employment_type=employment_type)

        is_active = request.query_params.get("is_active")
        if is_active is not None:
            queryset = queryset.filter(
                is_active=_parse_bool_param(is_active, "is_active")
            )

        return queryset

    @extend_schema(
        parameters=[
            OpenApiParameter(name="search", type=str, required=False),
            OpenApiParameter(name="organization", type=str, required=False),
            OpenApiParameter(name="branch", type=str, required=False),
            OpenApiParameter(name="department", type=str, required=False),
            OpenApiParameter(name="designation", type=str, required=False),
            OpenApiParameter(name="employment_status", type=str, required=False),
            OpenApiParameter(name="employment_type", type=str, required=False),
            OpenApiParameter(name="is_active", type=bool, required=False),
        ],
        responses={200: EmployeeSerializer(many=True)},
        summary="List Employees",
    )
    def get(self, request):
        queryset = self.get_queryset()

        paginator = self.pagination_class()
        page = paginator.paginate_queryset(
            queryset,
            request,
            view=self,
        )

        serializer = EmployeeSerializer(
            page,
            many=True,
        )

        return paginator.get_paginated_response(serializer.data)

    @extend_schema(
        request=EmployeeCreateSerializer,
        responses={201: EmployeeSerializer},
        summary="Create Employee",
    )
    def post(self, request):
        serializer = EmployeeCreateSerializer(data=request.data)

        if not serializer.is_valid():
            return Response(
                error_payload(
                    message="Employee creation failed.",
                    errors=serializer.errors,
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        enforce_organization_write_scope(
            request.user,
            serializer.validated_data.get("organization"),
        )

        employee = EmployeeService.create_employee(
            validated_data=serializer.validated_data
        )

        response_serializer = EmployeeSerializer(employee)

        return Response(
            success_payload(
                message="Employee created successfully.",
                data=response_serializer.data,
            ),
            status=status.HTTP_201_CREATED,
        )


class EmployeeDetailView(APIView):
    """
    Retrieve, update and soft-delete an employee.
    """

    def get_permissions(self):
        if self.request.method == "GET":
            return [EmployeeReadPermission()]
        return [EmployeeManagePermission()]

    def get_object(self, uuid):
        queryset = _scope_employee_queryset(
            Employee.objects.select_related(
                "user",
                "organization",
                "branch",
                "department",
                "designation",
                "reporting_manager",
            ),
            self.request.user,
        )
        try:
            return queryset.get(uuid=uuid)
        except Employee.DoesNotExist:
            return None

    @extend_schema(responses={200: EmployeeSerializer}, summary="Retrieve Employee")
    def get(self, request, uuid):
        employee = self.get_object(uuid)

        if employee is None:
            return Response(
                error_payload(message="Employee not found."),
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = EmployeeSerializer(employee)

        return Response(
            success_payload(
                message="Employee fetched successfully.",
                data=serializer.data,
            ),
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        request=EmployeeUpdateSerializer,
        responses={200: EmployeeSerializer},
        summary="Update Employee",
    )
    def put(self, request, uuid):
        employee = self.get_object(uuid)

        if employee is None:
            return Response(
                error_payload(message="Employee not found."),
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = EmployeeUpdateSerializer(
            employee,
            data=request.data,
        )

        if not serializer.is_valid():
            return Response(
                error_payload(
                    message="Employee update failed.",
                    errors=serializer.errors,
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        enforce_organization_write_scope(
            request.user,
            serializer.validated_data.get("organization", employee.organization),
        )

        employee = EmployeeService.update_employee(
            employee=employee,
            validated_data=serializer.validated_data,
        )

        response_serializer = EmployeeSerializer(employee)

        return Response(
            success_payload(
                message="Employee updated successfully.",
                data=response_serializer.data,
            ),
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        request=EmployeeUpdateSerializer,
        responses={200: EmployeeSerializer},
        summary="Partial Update Employee",
    )
    def patch(self, request, uuid):
        employee = self.get_object(uuid)

        if employee is None:
            return Response(
                error_payload(message="Employee not found."),
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = EmployeeUpdateSerializer(
            employee,
            data=request.data,
            partial=True,
        )

        if not serializer.is_valid():
            return Response(
                error_payload(
                    message="Employee update failed.",
                    errors=serializer.errors,
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        enforce_organization_write_scope(
            request.user,
            serializer.validated_data.get("organization", employee.organization),
        )

        employee = EmployeeService.update_employee(
            employee=employee,
            validated_data=serializer.validated_data,
        )

        response_serializer = EmployeeSerializer(employee)

        return Response(
            success_payload(
                message="Employee updated successfully.",
                data=response_serializer.data,
            ),
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        responses={
            200: inline_serializer(
                name="EmployeeDeleteResponse",
                fields={
                    "success": serializers.BooleanField(default=True),
                    "message": serializers.CharField(
                        default="Employee deleted successfully."
                    ),
                },
            )
        },
        summary="Delete Employee",
    )
    def delete(self, request, uuid):
        employee = self.get_object(uuid)

        if employee is None:
            return Response(
                error_payload(message="Employee not found."),
                status=status.HTTP_404_NOT_FOUND,
            )

        EmployeeService.delete_employee(employee=employee)
        AuditService.log(
            action="EMPLOYEE_DELETED",
            resource_type="Employee",
            resource_uuid=employee.uuid,
            actor=request.user,
            organization=employee.organization,
            details={"employee_code": employee.employee_code},
            request=request,
        )

        return Response(
            success_payload(
                message="Employee deleted successfully.",
                data=None,
            ),
            status=status.HTTP_200_OK,
        )


class EmployeeRestoreView(APIView):
    """
    Restore a soft-deleted employee.
    """

    permission_classes = [EmployeeManagePermission]

    @extend_schema(
        request=None,
        responses={200: EmployeeSerializer},
        summary="Restore Employee",
    )
    def post(self, request, uuid):
        queryset = scope_queryset_to_organization(
            Employee.all_objects.select_related(
                "user",
                "organization",
                "branch",
                "department",
                "designation",
                "reporting_manager",
            ),
            request.user,
            lookup="organization_id",
        )
        try:
            employee = queryset.get(uuid=uuid)
        except Employee.DoesNotExist:
            return Response(
                error_payload(message="Employee not found."),
                status=status.HTTP_404_NOT_FOUND,
            )

        if not employee.is_deleted:
            return Response(
                error_payload(message="Employee is not deleted."),
                status=status.HTTP_400_BAD_REQUEST,
            )

        employee = EmployeeService.restore_employee(employee=employee)
        AuditService.log(
            action="EMPLOYEE_RESTORED",
            resource_type="Employee",
            resource_uuid=employee.uuid,
            actor=request.user,
            organization=employee.organization,
            details={"employee_code": employee.employee_code},
            request=request,
        )

        serializer = EmployeeSerializer(employee)

        return Response(
            success_payload(
                message="Employee restored successfully.",
                data=serializer.data,
            ),
            status=status.HTTP_200_OK,
        )


class EmployeeActivateView(APIView):
    """
    Activate an employee.
    """

    permission_classes = [EmployeeManagePermission]

    @extend_schema(
        request=None,
        responses={200: EmployeeSerializer},
        summary="Activate Employee",
    )
    def post(self, request, uuid):
        queryset = scope_queryset_to_organization(
            Employee.objects.select_related(
                "user",
                "organization",
                "branch",
                "department",
                "designation",
                "reporting_manager",
            ),
            request.user,
            lookup="organization_id",
        )
        try:
            employee = queryset.get(uuid=uuid)
        except Employee.DoesNotExist:
            return Response(
                error_payload(message="Employee not found."),
                status=status.HTTP_404_NOT_FOUND,
            )

        if employee.is_active:
            return Response(
                error_payload(message="Employee is already active."),
                status=status.HTTP_400_BAD_REQUEST,
            )

        employee = EmployeeService.activate_employee(employee=employee)

        serializer = EmployeeSerializer(employee)

        return Response(
            success_payload(
                message="Employee activated successfully.",
                data=serializer.data,
            ),
            status=status.HTTP_200_OK,
        )


class EmployeeDeactivateView(APIView):
    """
    Deactivate an employee.
    """

    permission_classes = [EmployeeManagePermission]

    @extend_schema(
        request=None,
        responses={200: EmployeeSerializer},
        summary="Deactivate Employee",
    )
    def post(self, request, uuid):
        queryset = scope_queryset_to_organization(
            Employee.objects.select_related(
                "user",
                "organization",
                "branch",
                "department",
                "designation",
                "reporting_manager",
            ),
            request.user,
            lookup="organization_id",
        )
        try:
            employee = queryset.get(uuid=uuid)
        except Employee.DoesNotExist:
            return Response(
                error_payload(message="Employee not found."),
                status=status.HTTP_404_NOT_FOUND,
            )

        if not employee.is_active:
            return Response(
                error_payload(message="Employee is already inactive."),
                status=status.HTTP_400_BAD_REQUEST,
            )

        employee = EmployeeService.deactivate_employee(employee=employee)

        serializer = EmployeeSerializer(employee)

        return Response(
            success_payload(
                message="Employee deactivated successfully.",
                data=serializer.data,
            ),
            status=status.HTTP_200_OK,
        )

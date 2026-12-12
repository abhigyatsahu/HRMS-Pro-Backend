from datetime import date
import uuid as uuid_lib

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.shortcuts import get_object_or_404
from django.db.models import Q
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.utils.response import (
    error_payload,
    success_payload,
)
from apps.leaves.models import Leave
from apps.leaves.serializers import (
    LeaveCreateSerializer,
    LeaveReviewSerializer,
    LeaveSerializer,
    LeaveUpdateSerializer,
)
from apps.leaves.services.leaves import LeaveService
from apps.employees.models import Employee

REVIEW_ROLES = {
    "SUPER_ADMIN",
    "ADMIN",
    "HR_MANAGER",
    "MANAGER",
}


def validation_error_response(exc):
    detail = getattr(exc, "message_dict", None)
    if detail is None:
        detail = getattr(exc, "messages", [str(exc)])

    return Response(
        error_payload(
            message="Validation failed.",
            errors=detail,
        ),
        status=status.HTTP_400_BAD_REQUEST,
    )


class LeaveListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get_queryset(self, user):
        queryset = self.get_authorized_queryset()

        if user.role != "SUPER_ADMIN":
            if not user.organization_id:
                return None

            queryset = queryset.filter(
                employee__organization_id=user.organization_id
            )

        return queryset

    @extend_schema(
        operation_id="leaves_list",
        parameters=[
            OpenApiParameter(name="employee", type=str, required=False),
            OpenApiParameter(name="status", type=str, required=False),
            OpenApiParameter(name="leave_type", type=str, required=False),
            OpenApiParameter(name="start_date", type=str, required=False),
            OpenApiParameter(name="end_date", type=str, required=False),
            OpenApiParameter(name="search", type=str, required=False),
        ],
        responses={200: LeaveSerializer(many=True)},
        summary="List Leave Requests",
    )
    def get(self, request):
        queryset = self.get_queryset(request.user)

        if queryset is None:
            return Response(
                error_payload(
                    message=(
                        "User is not associated with an organization."
                    )
                ),
                status=status.HTTP_403_FORBIDDEN,
            )

        employee_uuid = request.query_params.get("employee")
        leave_status = request.query_params.get("status")
        leave_type = request.query_params.get("leave_type")
        start_date = request.query_params.get("start_date")
        end_date = request.query_params.get("end_date")
        search = request.query_params.get("search")

        if employee_uuid:
            try:
                parsed_employee_uuid = uuid_lib.UUID(str(employee_uuid))
            except (ValueError, TypeError, AttributeError):
                return Response(
                    error_payload(message="Invalid employee UUID."),
                    status=status.HTTP_400_BAD_REQUEST,
                )
            queryset = queryset.filter(
                employee__uuid=parsed_employee_uuid
            )

        if leave_status:
            queryset = queryset.filter(status=leave_status)

        if leave_type:
            queryset = queryset.filter(leave_type=leave_type)

        if start_date:
            try:
                parsed_start = date.fromisoformat(start_date)
            except (ValueError, TypeError):
                return Response(
                    error_payload(message="Invalid start_date. Use YYYY-MM-DD format."),
                    status=status.HTTP_400_BAD_REQUEST,
                )
            queryset = queryset.filter(end_date__gte=parsed_start)

        if end_date:
            try:
                parsed_end = date.fromisoformat(end_date)
            except (ValueError, TypeError):
                return Response(
                    error_payload(message="Invalid end_date. Use YYYY-MM-DD format."),
                    status=status.HTTP_400_BAD_REQUEST,
                )
            queryset = queryset.filter(start_date__lte=parsed_end)

        if search:
            from django.db.models import Q

            queryset = queryset.filter(
                Q(employee__employee_code__icontains=search)
                | Q(employee__first_name__icontains=search)
                | Q(employee__last_name__icontains=search)
                | Q(reason__icontains=search)
            )

        paginator = self._get_paginator()
        page = paginator.paginate_queryset(queryset, request)

        serializer = LeaveSerializer(page, many=True)

        return paginator.get_paginated_response(serializer.data)

    @staticmethod
    def _get_paginator():
        from apps.core.pagination.pagination import StandardPagination

        return StandardPagination()

    @extend_schema(
        request=LeaveCreateSerializer,
        responses={201: LeaveSerializer},
        summary="Apply For Leave",
    )
    def post(self, request):
        serializer = LeaveCreateSerializer(
            data=request.data,
            context={"request": request},
        )

        if not serializer.is_valid():
            return Response(
                error_payload(
                    message="Validation failed.",
                    errors=serializer.errors,
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            leave = LeaveService.create_leave(
                validated_data=serializer.validated_data,
            )
        except (DjangoValidationError, IntegrityError) as exc:
            if isinstance(exc, IntegrityError):
                return Response(
                    error_payload(
                        message=(
                            "The leave request conflicts with "
                            "an existing record."
                        )
                    ),
                    status=status.HTTP_400_BAD_REQUEST,
                )
            return validation_error_response(exc)

        return Response(
            success_payload(
                message="Leave request submitted successfully.",
                data=LeaveSerializer(leave).data,
            ),
            status=status.HTTP_201_CREATED,
        )

    def get_authorized_queryset(self):
        user = self.request.user
        role = user.role

        queryset = Leave.objects.select_related(
            "employee",
            "employee__organization",
            "reviewed_by",
        )

        # --------------------------------------------------
        # SUPER ADMIN - Access across all organizations
        # --------------------------------------------------
        if role == "SUPER_ADMIN":
            return queryset

        # --------------------------------------------------
        # Organization-level access
        # --------------------------------------------------
        if role in ["ADMIN", "HR_MANAGER"]:
            if not user.organization_id:
                raise PermissionDenied(
                    "User is not assigned to an organization."
                )

            return queryset.filter(
                employee__organization_id=user.organization_id
            )

        # --------------------------------------------------
        # MANAGER - Own leave + direct reporting team
        # --------------------------------------------------
        if role == "MANAGER":
            try:
                manager_employee = user.employee_profile
            except Employee.DoesNotExist:
                raise PermissionDenied(
                    "Manager employee profile is not configured."
                )

            return queryset.filter(
                Q(employee_id=manager_employee.id)
                | Q(employee__reporting_manager_id=manager_employee.id)
            )

        # --------------------------------------------------
        # EMPLOYEE - Own leave only
        # --------------------------------------------------
        if role == "EMPLOYEE":
            try:
                employee = user.employee_profile
            except Employee.DoesNotExist:
                raise PermissionDenied(
                    "Employee profile is not configured."
                )

            return queryset.filter(employee_id=employee.id)

        raise PermissionDenied("You do not have permission to view leave requests.")


class LeaveDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get_object(self, uuid, user):
        queryset = Leave.objects.select_related(
            "employee",
            "employee__organization",
            "employee__reporting_manager",
            "reviewed_by",
        )

        # --------------------------------------------------
        # SUPER ADMIN - Access across all organizations
        # --------------------------------------------------
        if user.role == "SUPER_ADMIN":
            pass

        # --------------------------------------------------
        # ADMIN / HR_MANAGER - Organization-level access
        # --------------------------------------------------
        elif user.role in ["ADMIN", "HR_MANAGER"]:
            if not user.organization_id:
                raise PermissionDenied(
                    "User is not assigned to an organization."
                )

            queryset = queryset.filter(
                employee__organization_id=user.organization_id
            )

        # --------------------------------------------------
        # MANAGER - Own leave + direct reports
        # --------------------------------------------------
        elif user.role == "MANAGER":
            if not user.organization_id:
                raise PermissionDenied(
                    "User is not assigned to an organization."
                )

            manager_employee = Employee.objects.filter(
                user=user
            ).first()

            if manager_employee is None:
                raise PermissionDenied(
                    "Manager employee profile is not configured."
                )

            queryset = queryset.filter(
                employee__organization_id=user.organization_id
            ).filter(
                Q(employee_id=manager_employee.id)
                | Q(employee__reporting_manager_id=manager_employee.id)
            )

        # --------------------------------------------------
        # EMPLOYEE - Own leave only
        # --------------------------------------------------
        elif user.role == "EMPLOYEE":
            if not user.organization_id:
                raise PermissionDenied(
                    "User is not assigned to an organization."
                )

            employee = Employee.objects.filter(
                user=user
            ).first()

            if employee is None:
                raise PermissionDenied(
                    "Employee profile is not configured."
                )

            queryset = queryset.filter(
                employee_id=employee.id
            )

        else:
            raise PermissionDenied(
                "You do not have permission to access leave requests."
            )

        return queryset.filter(uuid=uuid).first()

    @extend_schema(
        operation_id="leaves_retrieve_by_uuid",
        responses={200: LeaveSerializer},
        summary="Retrieve Leave Request",
    )
    def get(self, request, uuid):
        leave = self.get_object(uuid, request.user)

        if leave is None:
            return Response(
                error_payload(message="Leave request not found."),
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(
            success_payload(
                message="Leave request fetched successfully.",
                data=LeaveSerializer(leave).data,
            ),
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        request=LeaveUpdateSerializer,
        responses={200: LeaveSerializer},
        summary="Update Leave Request",
    )
    def put(self, request, uuid):
        return self._update(request, uuid, partial=False)

    @extend_schema(
        request=LeaveUpdateSerializer,
        responses={200: LeaveSerializer},
        summary="Partial Update Leave Request",
    )
    def patch(self, request, uuid):
        return self._update(request, uuid, partial=True)

    def _update(self, request, uuid, partial):
        leave = self.get_object(uuid, request.user)

        if leave is None:
            return Response(
                error_payload(message="Leave request not found."),
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = LeaveUpdateSerializer(
            leave,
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

        try:
            leave = LeaveService.update_leave(
                leave=leave,
                validated_data=serializer.validated_data,
            )
        except (DjangoValidationError, IntegrityError) as exc:
            if isinstance(exc, IntegrityError):
                return Response(
                    error_payload(
                        message="Unable to update the leave request."
                    ),
                    status=status.HTTP_400_BAD_REQUEST,
                )
            return validation_error_response(exc)

        return Response(
            success_payload(
                message="Leave request updated successfully.",
                data=LeaveSerializer(leave).data,
            ),
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        responses={
            200: inline_serializer(
                name="LeaveDeleteResponse",
                fields={
                    "success": serializers.BooleanField(default=True),
                    "message": serializers.CharField(
                        default="Leave request deleted successfully."
                    ),
                },
            )
        },
        summary="Delete Leave Request",
    )
    def delete(self, request, uuid):
        leave = self.get_object(uuid, request.user)

        if leave is None:
            return Response(
                error_payload(message="Leave request not found."),
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            LeaveService.delete_leave(leave=leave)
        except DjangoValidationError as exc:
            return validation_error_response(exc)

        return Response(
            success_payload(
                message="Leave request deleted successfully.",
                data=None,
            ),
            status=status.HTTP_200_OK,
        )


class LeaveRestoreView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=None,
        responses={200: LeaveSerializer},
        summary="Restore Leave Request",
    )
    def post(self, request, uuid):
        queryset = Leave.all_objects.select_related(
            "employee",
            "employee__organization",
            "reviewed_by",
        )

        role = request.user.role

        # Super Admin: unrestricted access
        if role == "SUPER_ADMIN":
            pass

        # Admin and HR: organization-wide access
        elif role in ("ADMIN", "HR_MANAGER"):
            if not request.user.organization_id:
                return Response(
                    error_payload(
                        message="User is not associated with an organization."
                    ),
                    status=status.HTTP_403_FORBIDDEN,
                )

            queryset = queryset.filter(
                employee__organization_id=request.user.organization_id
            )

        # Manager: own leave + direct reports
        elif role == "MANAGER":
            if not request.user.organization_id:
                return Response(
                    error_payload(
                        message="User is not associated with an organization."
                    ),
                    status=status.HTTP_403_FORBIDDEN,
                )

            manager_employee = Employee.objects.filter(
                user=request.user
            ).first()

            if not manager_employee:
                return Response(
                    error_payload(message="Employee profile not found."),
                    status=status.HTTP_403_FORBIDDEN,
                )

            queryset = queryset.filter(
                employee__organization_id=request.user.organization_id
            ).filter(
                Q(employee=manager_employee)
                | Q(employee__reporting_manager=manager_employee)
            )

        # Employee: own leave only
        elif role == "EMPLOYEE":
            employee = Employee.objects.filter(
                user=request.user
            ).first()

            if not employee:
                return Response(
                    error_payload(message="Employee profile not found."),
                    status=status.HTTP_403_FORBIDDEN,
                )

            queryset = queryset.filter(employee=employee)

        # Unknown role: deny
        else:
            return Response(
                error_payload(message="You do not have permission to restore leave requests."),
                status=status.HTTP_403_FORBIDDEN,
            )

        leave = queryset.filter(uuid=uuid).first()

        if not leave:
            return Response(
                error_payload(message="Leave request not found."),
                status=status.HTTP_404_NOT_FOUND,
            )

        if not leave.is_deleted:
            return Response(
                error_payload(
                    message="Leave request is already active."
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            LeaveService.restore_leave(leave=leave)
        except DjangoValidationError as exc:
            return validation_error_response(exc)

        return Response(
            success_payload(
                message="Leave request restored successfully.",
                data=LeaveSerializer(leave).data,
            ),
            status=status.HTTP_200_OK,
        )



class LeaveReviewView(APIView):
    permission_classes = [IsAuthenticated]
    review_action = None

    @extend_schema(
        request=LeaveReviewSerializer,
        responses={200: LeaveSerializer},
        summary="Review Leave Request",
    )
    def post(self, request, uuid):
        action = self.review_action

        if action not in {"approve", "reject"}:
            return Response(
                error_payload(
                    message="Invalid review action."
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        if request.user.role not in REVIEW_ROLES:
            return Response(
                error_payload(
                    message="You do not have permission to review leave."
                ),
                status=status.HTTP_403_FORBIDDEN,
            )

        queryset = Leave.objects.select_related(
            "employee",
            "employee__reporting_manager",
        )

        if request.user.role != "SUPER_ADMIN":
            if not request.user.organization_id:
                return Response(
                    error_payload(
                        message=(
                            "User is not associated with an organization."
                        )
                    ),
                    status=status.HTTP_403_FORBIDDEN,
                )

            queryset = queryset.filter(
                employee__organization_id=request.user.organization_id
            )

            # Restrict managers to their direct reporting employees
            if request.user.role == "MANAGER":
                manager_employee = getattr(
                    request.user,
                    "employee_profile",
                    None,
                )

                if manager_employee is None:
                    return Response(
                        error_payload(
                            message=(
                                "Manager is not linked to an employee profile."
                            )
                        ),
                        status=status.HTTP_403_FORBIDDEN,
                    )

                queryset = queryset.filter(
                    employee__reporting_manager=manager_employee
                )

        leave = queryset.filter(uuid=uuid).first()

        if leave is None:
            return Response(
                error_payload(
                    message="Leave request not found."
                ),
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = LeaveReviewSerializer(
            data=request.data,
            context={"action": action},
        )

        if not serializer.is_valid():
            return Response(
                error_payload(
                    message="Validation failed.",
                    errors=serializer.errors,
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        remarks = serializer.validated_data.get(
            "reviewer_remarks", ""
        )

        try:
            if action == "approve":
                leave = LeaveService.approve_leave(
                    leave=leave,
                    reviewer=request.user,
                    remarks=remarks,
                )
            else:
                leave = LeaveService.reject_leave(
                    leave=leave,
                    reviewer=request.user,
                    remarks=remarks,
                )
        except DjangoValidationError as exc:
            return validation_error_response(exc)

        action_message = (
            "approved" if action == "approve" else "rejected"
        )

        return Response(
            success_payload(
                message=f"Leave request {action_message} successfully.",
                data=LeaveSerializer(leave).data,
            ),
            status=status.HTTP_200_OK,
        )


class LeaveApproveView(LeaveReviewView):
    review_action = "approve"


class LeaveRejectView(LeaveReviewView):
    review_action = "reject"


class LeaveCancelView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=None,
        responses={200: LeaveSerializer},
        summary="Cancel Leave Request",
    )
    def post(self, request, uuid):
        queryset = Leave.objects.select_related(
            "employee",
            "employee__reporting_manager",
        )

        if request.user.role != "SUPER_ADMIN":
            if not request.user.organization_id:
                return Response(
                    error_payload(
                        message=(
                            "User is not associated with an organization."
                        )
                    ),
                    status=status.HTTP_403_FORBIDDEN,
                )

            queryset = queryset.filter(
                employee__organization_id=request.user.organization_id
            )

            # Employees can only access their own leaves (other leaves result in 404)
            if request.user.role == "EMPLOYEE":
                employee = getattr(
                    request.user,
                    "employee_profile",
                    None,
                )
                if employee is None:
                    employee = Employee.objects.filter(
                        user=request.user
                    ).first()

                if employee is None:
                    return Response(
                        error_payload(
                            message=(
                                "Employee is not linked to an employee profile."
                            )
                        ),
                        status=status.HTTP_403_FORBIDDEN,
                    )

                queryset = queryset.filter(employee=employee)

            elif request.user.role == "MANAGER":
                manager_employee = getattr(
                    request.user,
                    "employee_profile",
                    None,
                )
                if manager_employee is None:
                    manager_employee = Employee.objects.filter(
                        user=request.user
                    ).first()

                if manager_employee is None:
                    return Response(
                        error_payload(
                            message=(
                                "Manager is not linked to an employee profile."
                            )
                        ),
                        status=status.HTTP_403_FORBIDDEN,
                    )

        leave = queryset.filter(uuid=uuid).first()

        if leave is None:
            return Response(
                error_payload(message="Leave request not found."),
                status=status.HTTP_404_NOT_FOUND,
            )

        # Managers can cancel leaves only for their direct reports (or their own)
        if request.user.role == "MANAGER":
            manager_employee = getattr(
                request.user,
                "employee_profile",
                None,
            )
            if manager_employee is None:
                manager_employee = Employee.objects.filter(
                    user=request.user
                ).first()

            if (
                leave.employee_id != manager_employee.id
                and leave.employee.reporting_manager_id != manager_employee.id
            ):
                return Response(
                    error_payload(
                        message=(
                            "You do not have permission to cancel this request."
                        )
                    ),
                    status=status.HTTP_403_FORBIDDEN,
                )

        elif request.user.role != "EMPLOYEE" and request.user.role not in REVIEW_ROLES:
            return Response(
                error_payload(
                    message=(
                        "You do not have permission to cancel this request."
                    )
                ),
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            leave = LeaveService.cancel_leave(leave=leave)
        except DjangoValidationError as exc:
            return validation_error_response(exc)

        return Response(
            success_payload(
                message="Leave request cancelled successfully.",
                data=LeaveSerializer(leave).data,
            ),
            status=status.HTTP_200_OK,
        )
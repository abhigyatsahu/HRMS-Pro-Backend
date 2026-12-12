from datetime import date
from apps.employees.models import Employee
from django.db import IntegrityError
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.attendance.permissions import (
    get_attendance_queryset,
    can_manage_employee,
    can_perform_self_attendance,
)
from apps.attendance.models import (
    Attendance,
    OrganizationAttendanceConfig,
)
from apps.attendance.serializers import (
    AttendanceCreateSerializer,
    AttendanceSerializer,
    AttendanceUpdateSerializer,
)
from django.utils import timezone
from apps.attendance.services import AttendanceService
from apps.common.utils.response import error_payload, success_payload
from apps.core.pagination.pagination import StandardPagination
from django.core.exceptions import ValidationError as DjangoValidationError
import uuid

from datetime import date
from zoneinfo import ZoneInfo

from django.db.models import Q

def parse_date_param(value, field_name):
    """
    Parse an ISO date string (YYYY-MM-DD).
    Returns a date object or raises ValueError.
    """
    try:
        return date.fromisoformat(value)
    except (ValueError, TypeError):
        raise ValueError(
            f"Invalid {field_name}. Use YYYY-MM-DD format."
        )


def get_employee_local_date(employee):
    """
    Get today's date using the employee organization's
    configured timezone.

    Falls back to Django's current timezone when no active
    attendance configuration exists.
    """
    config = OrganizationAttendanceConfig.objects.filter(
        organization=employee.organization,
        is_active=True,
    ).first()

    if config:
        return timezone.localdate(
            timezone=ZoneInfo(config.timezone)
        )

    return timezone.localdate()


def get_employee_by_uuid(employee_uuid):
    """
    Validate employee UUID before querying the database.
    """
    try:
        parsed_uuid = uuid.UUID(str(employee_uuid))
    except (ValueError, TypeError, AttributeError):
        raise ValueError("Invalid employee UUID.")

    try:
        return Employee.objects.get(uuid=parsed_uuid)
    except Employee.DoesNotExist:
        return None

class AttendanceListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="attendance_list",
        parameters=[
            OpenApiParameter(name="employee", type=str, required=False),
            OpenApiParameter(name="date", type=str, required=False),
            OpenApiParameter(name="start_date", type=str, required=False),
            OpenApiParameter(name="end_date", type=str, required=False),
            OpenApiParameter(name="status", type=str, required=False),
            OpenApiParameter(name="search", type=str, required=False),
        ],
        responses={200: AttendanceSerializer(many=True)},
        summary="List Attendance Records",
    )
    def get(self, request):
        queryset = get_attendance_queryset(request.user)

        employee_uuid = request.query_params.get("employee")
        attendance_date = request.query_params.get("date")
        start_date = request.query_params.get("start_date")
        end_date = request.query_params.get("end_date")
        attendance_status = request.query_params.get("status")
        search = request.query_params.get("search")

        if employee_uuid:
            try:
                parsed_employee_uuid = uuid.UUID(str(employee_uuid))
            except (ValueError, TypeError, AttributeError):
                return Response(
                    error_payload(message="Invalid employee UUID."),
                    status=status.HTTP_400_BAD_REQUEST,
                )
            queryset = queryset.filter(
                employee__uuid=parsed_employee_uuid
            )

        try:
            if attendance_date:
                attendance_date = parse_date_param(
                    attendance_date,
                    "date",
                )

                queryset = queryset.filter(
                    attendance_date=attendance_date
                )

            if start_date:
                start_date = parse_date_param(
                    start_date,
                    "start_date",
                )

            if end_date:
                end_date = parse_date_param(
                    end_date,
                    "end_date",
                )

            if start_date and end_date and start_date > end_date:
                return Response(
                    error_payload(
                        message="Start date cannot be after end date.",
                        errors={
                            "start_date": [
                                "Start date must be before or equal to end date."
                            ]
                        },
                    ),
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if start_date:
                queryset = queryset.filter(
                    attendance_date__gte=start_date
                )

            if end_date:
                queryset = queryset.filter(
                    attendance_date__lte=end_date
                )

        except ValueError as exc:
            return Response(
                error_payload(message=str(exc)),
                status=status.HTTP_400_BAD_REQUEST,
            )

        if attendance_status:
            queryset = queryset.filter(
                status=attendance_status
            )

        if search:
            queryset = queryset.filter(
                Q(employee__employee_code__icontains=search)
                | Q(employee__first_name__icontains=search)
                | Q(employee__last_name__icontains=search)
                | Q(employee__work_email__icontains=search)
            )

        queryset = queryset.order_by(
            "-attendance_date",
            "employee__employee_code",
        )

        paginator = StandardPagination()

        page = paginator.paginate_queryset(
            queryset,
            request,
            view=self,
        )

        serializer = AttendanceSerializer(
            page,
            many=True,
        )

        return paginator.get_paginated_response(
            serializer.data
        )

    @extend_schema(
        request=AttendanceCreateSerializer,
        responses={201: AttendanceSerializer},
        summary="Create Attendance Record",
    )
    def post(self, request):
        serializer = AttendanceCreateSerializer(
            data=request.data
        )

        if not serializer.is_valid():
            return Response(
                error_payload(
                    message="Validation failed.",
                    errors=serializer.errors,
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        employee = serializer.validated_data["employee"]

        # Validate organization access before creating attendance
        if not can_manage_employee(request.user, employee):
            return Response(
                error_payload(
                    message="You do not have permission to create attendance for this employee."
                ),
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            attendance = AttendanceService.create_attendance(
                validated_data=serializer.validated_data
            )

        except IntegrityError:
            return Response(
                error_payload(
                    message=(
                        "Attendance already exists for this "
                        "employee on this date."
                    )
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        response_serializer = AttendanceSerializer(
            attendance
        )

        return Response(
            success_payload(
                message="Attendance created successfully.",
                data=response_serializer.data,
            ),
            status=status.HTTP_201_CREATED,
        )


class AttendanceDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get_object(self, uuid, user):
        queryset = get_attendance_queryset(user)

        try:
            return queryset.get(uuid=uuid)
        except Attendance.DoesNotExist:
            return None

    @extend_schema(
        operation_id="attendance_retrieve_by_uuid",
        responses={200: AttendanceSerializer},
        summary="Retrieve Attendance Record",
    )
    def get(self, request, uuid):
        attendance = self.get_object(
            uuid,
            request.user,
        )

        if not attendance:
            return Response(
                error_payload(
                    message="Attendance not found."
                ),
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = AttendanceSerializer(attendance)

        return Response(
            success_payload(
                message="Attendance fetched successfully.",
                data=serializer.data,
            ),
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        request=AttendanceUpdateSerializer,
        responses={200: AttendanceSerializer},
        summary="Update Attendance Record",
    )
    def put(self, request, uuid):
        attendance = self.get_object(
            uuid,
            request.user,
        )

        if not attendance:
            return Response(
                error_payload(
                    message="Attendance not found."
                ),
                status=status.HTTP_404_NOT_FOUND,
            )

        if not can_manage_employee(
                request.user,
                attendance.employee,
        ):
            return Response(
                error_payload(
                    message="You do not have permission to update this attendance."
                ),
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = AttendanceUpdateSerializer(
            attendance,
            data=request.data,
        )

        if not serializer.is_valid():
            return Response(
                error_payload(
                    message="Validation failed.",
                    errors=serializer.errors,
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        target_employee = serializer.validated_data.get("employee", attendance.employee)
        if not can_manage_employee(request.user, target_employee):
            return Response(
                error_payload(
                    message="You do not have permission to assign attendance to this employee."
                ),
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            attendance = AttendanceService.update_attendance(
                attendance=attendance,
                validated_data=serializer.validated_data,
            )

        except IntegrityError:
            return Response(
                error_payload(
                    message=(
                        "Attendance already exists for this "
                        "employee on this date."
                    )
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        response_serializer = AttendanceSerializer(
            attendance
        )

        return Response(
            success_payload(
                message="Attendance updated successfully.",
                data=response_serializer.data,
            ),
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        request=AttendanceUpdateSerializer,
        responses={200: AttendanceSerializer},
        summary="Partial Update Attendance Record",
    )
    def patch(self, request, uuid):
        attendance = self.get_object(
            uuid,
            request.user,
        )

        if not attendance:
            return Response(
                error_payload(
                    message="Attendance not found."
                ),
                status=status.HTTP_404_NOT_FOUND,
            )

        if not can_manage_employee(
                request.user,
                attendance.employee,
        ):
            return Response(
                error_payload(
                    message="You do not have permission to update this attendance."
                ),
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = AttendanceUpdateSerializer(
            attendance,
            data=request.data,
            partial=True,
        )

        if not serializer.is_valid():
            return Response(
                error_payload(
                    message="Validation failed.",
                    errors=serializer.errors,
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        target_employee = serializer.validated_data.get("employee", attendance.employee)
        if not can_manage_employee(request.user, target_employee):
            return Response(
                error_payload(
                    message="You do not have permission to assign attendance to this employee."
                ),
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            attendance = AttendanceService.update_attendance(
                attendance=attendance,
                validated_data=serializer.validated_data,
            )

        except IntegrityError:
            return Response(
                error_payload(
                    message=(
                        "Attendance already exists for this "
                        "employee on this date."
                    )
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        response_serializer = AttendanceSerializer(
            attendance
        )

        return Response(
            success_payload(
                message="Attendance updated successfully.",
                data=response_serializer.data,
            ),
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        responses={
            200: inline_serializer(
                name="AttendanceDeleteResponse",
                fields={
                    "success": serializers.BooleanField(default=True),
                    "message": serializers.CharField(
                        default="Attendance deleted successfully."
                    ),
                },
            )
        },
        summary="Delete Attendance Record",
    )
    def delete(self, request, uuid):
        attendance = self.get_object(
            uuid,
            request.user,
        )

        if not attendance:
            return Response(
                error_payload(
                    message="Attendance not found."
                ),
                status=status.HTTP_404_NOT_FOUND,
            )

        if not can_manage_employee(
                request.user,
                attendance.employee,
        ):
            return Response(
                error_payload(
                    message="You do not have permission to delete this attendance."
                ),
                status=status.HTTP_403_FORBIDDEN,
            )

        AttendanceService.delete_attendance(
            attendance=attendance
        )

        return Response(
            success_payload(
                message="Attendance deleted successfully.",
                data=None,
            ),
            status=status.HTTP_200_OK,
        )


class AttendanceRestoreView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=None,
        responses={200: AttendanceSerializer},
        summary="Restore Attendance Record",
    )
    def post(self, request, uuid):
        queryset = get_attendance_queryset(
            request.user,
            include_deleted=True,
        )

        try:
            attendance = queryset.get(uuid=uuid)

        except Attendance.DoesNotExist:
            return Response(
                error_payload(
                    message="Attendance not found."
                ),
                status=status.HTTP_404_NOT_FOUND,
            )

        # Check whether the user can restore this employee's attendance.
        if not can_manage_employee(
            request.user,
            attendance.employee,
        ):
            return Response(
                error_payload(
                    message="You do not have permission to restore this attendance."
                ),
                status=status.HTTP_403_FORBIDDEN,
            )

        if not attendance.is_deleted:
            return Response(
                error_payload(
                    message="Attendance is already active."
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            AttendanceService.restore_attendance(
                attendance=attendance
            )
        except IntegrityError:
            return Response(
                error_payload(
                    message=(
                        "Cannot restore attendance. "
                        "An active attendance record already exists "
                        "for this employee and date."
                    )
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = AttendanceSerializer(attendance)

        return Response(
            success_payload(
                message="Attendance restored successfully.",
                data=serializer.data,
            ),
            status=status.HTTP_200_OK,
        )



class AttendanceCheckInView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=inline_serializer(
            name="AttendanceCheckInRequest",
            fields={
                "employee": serializers.UUIDField(),
                "attendance_date": serializers.DateField(required=False),
            },
        ),
        responses={200: AttendanceSerializer},
        summary="Employee Check-In",
    )
    def post(self, request):
        employee_uuid = request.data.get("employee")
        attendance_date = request.data.get("attendance_date")

        if not employee_uuid:
            return Response(
                error_payload(
                    message="Employee is required.",
                    errors={
                        "employee": ["This field is required."]
                    },
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            employee = get_employee_by_uuid(employee_uuid)

        except ValueError as exc:
            return Response(
                error_payload(
                    message=str(exc),
                    errors={
                        "employee": [str(exc)]
                    },
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        if employee is None:
            return Response(
                error_payload(message="Employee not found."),
                status=status.HTTP_404_NOT_FOUND,
            )

        # Organization validation
        if not can_perform_self_attendance(
                request.user,
                employee,
        ):
            return Response(
                error_payload(
                    message="You do not have permission to check in this employee."
                ),
                status=status.HTTP_403_FORBIDDEN,
            )

        # Date validation
        if attendance_date:
            try:
                attendance_date = date.fromisoformat(attendance_date)
            except (ValueError, TypeError):
                return Response(
                    error_payload(
                        message="Invalid attendance date.",
                        errors={
                            "attendance_date": [
                                "Use YYYY-MM-DD format."
                            ]
                        },
                    ),
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if attendance_date > get_employee_local_date(employee):
                return Response(
                    error_payload(
                        message="Attendance date cannot be in the future.",
                        errors={
                            "attendance_date": [
                                "Future attendance dates are not allowed."
                            ]
                        },
                    ),
                    status=status.HTTP_400_BAD_REQUEST,
                )

        try:
            attendance = AttendanceService.check_in(
                employee=employee,
                attendance_date=attendance_date,
            )
        except (ValueError, DjangoValidationError) as exc:
            message = (
                "; ".join(exc.messages)
                if isinstance(exc, DjangoValidationError)
                else str(exc)
            )

            return Response(
                error_payload(message=message),
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = AttendanceSerializer(attendance)

        return Response(
            success_payload(
                message="Employee checked in successfully.",
                data=serializer.data,
            ),
            status=status.HTTP_200_OK,
        )



class AttendanceCheckOutView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=inline_serializer(
            name="AttendanceCheckOutRequest",
            fields={
                "employee": serializers.UUIDField(),
                "attendance_date": serializers.DateField(required=False),
            },
        ),
        responses={200: AttendanceSerializer},
        summary="Employee Check-Out",
    )
    def post(self, request):
        employee_uuid = request.data.get("employee")
        attendance_date = request.data.get("attendance_date")

        if not employee_uuid:
            return Response(
                error_payload(
                    message="Employee is required.",
                    errors={
                        "employee": [
                            "This field is required."
                        ]
                    },
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            employee = get_employee_by_uuid(employee_uuid)
        except ValueError:
            return Response(
                error_payload(message="Invalid employee UUID."),
                status=status.HTTP_400_BAD_REQUEST,
            )

        if employee is None:
            return Response(
                error_payload(
                    message="Employee not found."
                ),
                status=status.HTTP_404_NOT_FOUND,
            )

        if not can_perform_self_attendance(
                request.user,
                employee,
        ):
            return Response(
                error_payload(
                    message="You do not have permission to check out this employee."
                ),
                status=status.HTTP_403_FORBIDDEN,
            )

        if attendance_date:
            try:
                attendance_date = date.fromisoformat(attendance_date)
            except (ValueError, TypeError):
                return Response(
                    error_payload(
                        message="Invalid attendance date.",
                        errors={
                            "attendance_date": [
                                "Use YYYY-MM-DD format."
                            ]
                        },
                    ),
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if attendance_date > get_employee_local_date(employee):
                return Response(
                    error_payload(
                        message="Attendance date cannot be in the future.",
                        errors={
                            "attendance_date": [
                                "Future attendance dates are not allowed."
                            ]
                        },
                    ),
                    status=status.HTTP_400_BAD_REQUEST,
                )

        try:
            attendance = AttendanceService.check_out(
                employee=employee,
                attendance_date=attendance_date,
            )


        except (ValueError, DjangoValidationError) as exc:

            message = (

                "; ".join(exc.messages)

                if isinstance(exc, DjangoValidationError)

                else str(exc)

            )

            return Response(

                error_payload(message=message),

                status=status.HTTP_400_BAD_REQUEST,

            )

        serializer = AttendanceSerializer(attendance)

        return Response(
            success_payload(
                message="Employee checked out successfully.",
                data=serializer.data,
            ),
            status=status.HTTP_200_OK,
        )
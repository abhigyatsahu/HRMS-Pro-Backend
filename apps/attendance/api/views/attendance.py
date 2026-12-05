from datetime import date
from apps.employees.models import Employee
from django.db import IntegrityError
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.attendance.models import Attendance
from apps.attendance.serializers import (
    AttendanceCreateSerializer,
    AttendanceSerializer,
    AttendanceUpdateSerializer,
)
from django.utils import timezone
from apps.attendance.services import AttendanceService
from apps.common.utils.response import error_payload, success_payload
from apps.core.pagination.pagination import StandardPagination


class AttendanceListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        queryset = Attendance.objects.select_related(
            "employee",
        ).all()

        if request.user.role != "SUPER_ADMIN":
            if not request.user.organization:
                return Response(
                    error_payload(
                        message="User is not associated with an organization."
                    ),
                    status=status.HTTP_403_FORBIDDEN,
                )

            queryset = queryset.for_organization(
                request.user.organization
            )

        employee_uuid = request.query_params.get("employee")
        attendance_date = request.query_params.get("date")
        start_date = request.query_params.get("start_date")
        end_date = request.query_params.get("end_date")
        attendance_status = request.query_params.get("status")
        search = request.query_params.get("search")

        if employee_uuid:
            queryset = queryset.filter(
                employee__uuid=employee_uuid
            )

        if attendance_date:
            queryset = queryset.filter(
                attendance_date=attendance_date
            )

        if start_date:
            queryset = queryset.filter(
                attendance_date__gte=start_date
            )

        if end_date:
            queryset = queryset.filter(
                attendance_date__lte=end_date
            )

        if attendance_status:
            queryset = queryset.filter(
                status=attendance_status
            )

        if search:
            queryset = queryset.filter(
                employee__employee_code__icontains=search
            ) | queryset.filter(
                employee__first_name__icontains=search
            ) | queryset.filter(
                employee__last_name__icontains=search
            ) | queryset.filter(
                employee__work_email__icontains=search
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
        if request.user.role != "SUPER_ADMIN":
            if not request.user.organization_id:
                return Response(
                    error_payload(
                        message="User is not associated with an organization."
                    ),
                    status=status.HTTP_403_FORBIDDEN,
                )

            if employee.organization_id != request.user.organization_id:
                return Response(
                    error_payload(
                        message="You do not have access to this employee."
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
        queryset = Attendance.objects.select_related(
            "employee",
        )

        if user.role != "SUPER_ADMIN":
            if not user.organization:
                return None

            queryset = queryset.for_organization(
                user.organization
            )

        try:
            return queryset.get(uuid=uuid)
        except Attendance.DoesNotExist:
            return None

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

    def post(self, request, uuid):
        queryset = Attendance.all_objects.select_related(
            "employee",
        )

        if request.user.role != "SUPER_ADMIN":
            if not request.user.organization:
                return Response(
                    error_payload(
                        message=(
                            "User is not associated with an "
                            "organization."
                        )
                    ),
                    status=status.HTTP_403_FORBIDDEN,
                )

            queryset = queryset.filter(
                employee__organization=request.user.organization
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

        serializer = AttendanceSerializer(
            attendance
        )

        return Response(
            success_payload(
                message="Attendance restored successfully.",
                data=serializer.data,
            ),
            status=status.HTTP_200_OK,
        )



class AttendanceCheckInView(APIView):
    permission_classes = [IsAuthenticated]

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
            employee = Employee.objects.get(uuid=employee_uuid)
        except Employee.DoesNotExist:
            return Response(
                error_payload(message="Employee not found."),
                status=status.HTTP_404_NOT_FOUND,
            )

        # Organization validation
        if request.user.role != "SUPER_ADMIN":
            if not request.user.organization_id:
                return Response(
                    error_payload(
                        message="User is not associated with an organization."
                    ),
                    status=status.HTTP_403_FORBIDDEN,
                )

            if employee.organization_id != request.user.organization_id:
                return Response(
                    error_payload(
                        message="You do not have access to this employee."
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

            if attendance_date > timezone.localdate():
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
        except ValueError as exc:
            return Response(
                error_payload(message=str(exc)),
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
            employee = Employee.objects.get(
                uuid=employee_uuid
            )
        except Employee.DoesNotExist:
            return Response(
                error_payload(
                    message="Employee not found."
                ),
                status=status.HTTP_404_NOT_FOUND,
            )

        if request.user.role != "SUPER_ADMIN":
            if not request.user.organization_id:
                return Response(
                    error_payload(
                        message="User is not associated with an organization."
                    ),
                    status=status.HTTP_403_FORBIDDEN,
                )

            if employee.organization_id != request.user.organization_id:
                return Response(
                    error_payload(
                        message="You do not have access to this employee."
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

            if attendance_date > timezone.localdate():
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

        except ValueError as exc:
            return Response(
                error_payload(
                    message=str(exc)
                ),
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
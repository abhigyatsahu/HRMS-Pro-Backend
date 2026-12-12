from rest_framework import generics, status
from rest_framework.response import Response

from apps.accounts.models import User
from apps.attendance.models import (
    DesignationShiftAssignment,
    EmployeeShiftAssignment,
    OrganizationAttendanceConfig,
    OrganizationHoliday,
    Shift,
)
from apps.attendance.serializers.config import (
    DesignationShiftAssignmentSerializer,
    EmployeeShiftAssignmentSerializer,
    OrganizationAttendanceConfigSerializer,
    OrganizationHolidaySerializer,
    ShiftSerializer,
)
from apps.common.permissions import RolePermission
from apps.common.utils import (
    enforce_organization_write_scope,
    scope_queryset_to_organization,
    success_payload,
)


class AttendanceConfigReadPermission(RolePermission):
    allowed_roles = {
        User.Role.SUPER_ADMIN,
        User.Role.ADMIN,
        User.Role.HR_MANAGER,
        User.Role.MANAGER,
        User.Role.EMPLOYEE,
    }


class AttendanceConfigManagePermission(RolePermission):
    allowed_roles = {
        User.Role.SUPER_ADMIN,
        User.Role.ADMIN,
        User.Role.HR_MANAGER,
    }


class _OrgScopedConfigMixin:
    org_lookup = "organization_id"

    def get_permissions(self):
        if self.request.method == "GET":
            return [AttendanceConfigReadPermission()]
        return [AttendanceConfigManagePermission()]

    def get_queryset(self):
        return scope_queryset_to_organization(
            super().get_queryset(),
            self.request.user,
            lookup=self.org_lookup,
        )


class ShiftListCreateView(_OrgScopedConfigMixin, generics.ListCreateAPIView):
    queryset = Shift.objects.select_related("organization").order_by("name")
    serializer_class = ShiftSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        enforce_organization_write_scope(
            request.user, serializer.validated_data.get("organization")
        )
        obj = serializer.save()
        return Response(
            success_payload(
                message="Shift created successfully.",
                data=self.get_serializer(obj).data,
            ),
            status=status.HTTP_201_CREATED,
        )


class ShiftDetailView(_OrgScopedConfigMixin, generics.RetrieveUpdateDestroyAPIView):
    queryset = Shift.objects.select_related("organization").all()
    serializer_class = ShiftSerializer
    lookup_field = "uuid"

    def retrieve(self, request, *args, **kwargs):
        return Response(
            success_payload(
                message="Shift retrieved successfully.",
                data=self.get_serializer(self.get_object()).data,
            ),
            status=status.HTTP_200_OK,
        )

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(
            instance, data=request.data, partial=kwargs.pop("partial", False)
        )
        serializer.is_valid(raise_exception=True)
        enforce_organization_write_scope(
            request.user,
            serializer.validated_data.get("organization", instance.organization),
        )
        obj = serializer.save()
        return Response(
            success_payload(
                message="Shift updated successfully.",
                data=self.get_serializer(obj).data,
            ),
            status=status.HTTP_200_OK,
        )

    def destroy(self, request, *args, **kwargs):
        self.get_object().delete()
        return Response(
            success_payload(message="Shift deleted successfully.", data=None),
            status=status.HTTP_200_OK,
        )


class OrganizationAttendanceConfigListCreateView(
    _OrgScopedConfigMixin, generics.ListCreateAPIView
):
    queryset = OrganizationAttendanceConfig.objects.select_related(
        "organization", "default_shift"
    ).order_by("organization__name")
    serializer_class = OrganizationAttendanceConfigSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        enforce_organization_write_scope(
            request.user, serializer.validated_data.get("organization")
        )
        obj = serializer.save()
        return Response(
            success_payload(
                message="Attendance configuration created successfully.",
                data=self.get_serializer(obj).data,
            ),
            status=status.HTTP_201_CREATED,
        )


class OrganizationAttendanceConfigDetailView(
    _OrgScopedConfigMixin, generics.RetrieveUpdateDestroyAPIView
):
    queryset = OrganizationAttendanceConfig.objects.select_related(
        "organization", "default_shift"
    ).all()
    serializer_class = OrganizationAttendanceConfigSerializer
    lookup_field = "uuid"

    def retrieve(self, request, *args, **kwargs):
        return Response(
            success_payload(
                message="Attendance configuration retrieved successfully.",
                data=self.get_serializer(self.get_object()).data,
            ),
            status=status.HTTP_200_OK,
        )

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(
            instance, data=request.data, partial=kwargs.pop("partial", False)
        )
        serializer.is_valid(raise_exception=True)
        enforce_organization_write_scope(
            request.user,
            serializer.validated_data.get("organization", instance.organization),
        )
        obj = serializer.save()
        return Response(
            success_payload(
                message="Attendance configuration updated successfully.",
                data=self.get_serializer(obj).data,
            ),
            status=status.HTTP_200_OK,
        )

    def destroy(self, request, *args, **kwargs):
        self.get_object().delete()
        return Response(
            success_payload(
                message="Attendance configuration deleted successfully.", data=None
            ),
            status=status.HTTP_200_OK,
        )


class OrganizationHolidayListCreateView(
    _OrgScopedConfigMixin, generics.ListCreateAPIView
):
    queryset = OrganizationHoliday.objects.select_related("organization").order_by(
        "holiday_date"
    )
    serializer_class = OrganizationHolidaySerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        enforce_organization_write_scope(
            request.user, serializer.validated_data.get("organization")
        )
        obj = serializer.save()
        return Response(
            success_payload(
                message="Holiday created successfully.",
                data=self.get_serializer(obj).data,
            ),
            status=status.HTTP_201_CREATED,
        )


class OrganizationHolidayDetailView(
    _OrgScopedConfigMixin, generics.RetrieveUpdateDestroyAPIView
):
    queryset = OrganizationHoliday.objects.select_related("organization").all()
    serializer_class = OrganizationHolidaySerializer
    lookup_field = "uuid"

    def retrieve(self, request, *args, **kwargs):
        return Response(
            success_payload(
                message="Holiday retrieved successfully.",
                data=self.get_serializer(self.get_object()).data,
            ),
            status=status.HTTP_200_OK,
        )

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(
            instance, data=request.data, partial=kwargs.pop("partial", False)
        )
        serializer.is_valid(raise_exception=True)
        enforce_organization_write_scope(
            request.user,
            serializer.validated_data.get("organization", instance.organization),
        )
        obj = serializer.save()
        return Response(
            success_payload(
                message="Holiday updated successfully.",
                data=self.get_serializer(obj).data,
            ),
            status=status.HTTP_200_OK,
        )

    def destroy(self, request, *args, **kwargs):
        self.get_object().delete()
        return Response(
            success_payload(message="Holiday deleted successfully.", data=None),
            status=status.HTTP_200_OK,
        )


class DesignationShiftAssignmentListCreateView(
    _OrgScopedConfigMixin, generics.ListCreateAPIView
):
    queryset = DesignationShiftAssignment.objects.select_related(
        "organization", "designation", "shift"
    ).order_by("-effective_from")
    serializer_class = DesignationShiftAssignmentSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        enforce_organization_write_scope(
            request.user, serializer.validated_data.get("organization")
        )
        obj = serializer.save()
        return Response(
            success_payload(
                message="Designation shift assignment created successfully.",
                data=self.get_serializer(obj).data,
            ),
            status=status.HTTP_201_CREATED,
        )


class DesignationShiftAssignmentDetailView(
    _OrgScopedConfigMixin, generics.RetrieveUpdateDestroyAPIView
):
    queryset = DesignationShiftAssignment.objects.select_related(
        "organization", "designation", "shift"
    ).all()
    serializer_class = DesignationShiftAssignmentSerializer
    lookup_field = "uuid"

    def retrieve(self, request, *args, **kwargs):
        return Response(
            success_payload(
                message="Designation shift assignment retrieved successfully.",
                data=self.get_serializer(self.get_object()).data,
            ),
            status=status.HTTP_200_OK,
        )

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(
            instance, data=request.data, partial=kwargs.pop("partial", False)
        )
        serializer.is_valid(raise_exception=True)
        enforce_organization_write_scope(
            request.user,
            serializer.validated_data.get("organization", instance.organization),
        )
        obj = serializer.save()
        return Response(
            success_payload(
                message="Designation shift assignment updated successfully.",
                data=self.get_serializer(obj).data,
            ),
            status=status.HTTP_200_OK,
        )

    def destroy(self, request, *args, **kwargs):
        self.get_object().delete()
        return Response(
            success_payload(
                message="Designation shift assignment deleted successfully.",
                data=None,
            ),
            status=status.HTTP_200_OK,
        )


class EmployeeShiftAssignmentListCreateView(
    _OrgScopedConfigMixin, generics.ListCreateAPIView
):
    org_lookup = "employee__organization_id"
    queryset = EmployeeShiftAssignment.objects.select_related(
        "employee", "shift", "assigned_by"
    ).order_by("-effective_from")
    serializer_class = EmployeeShiftAssignmentSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        employee = serializer.validated_data["employee"]
        enforce_organization_write_scope(request.user, employee.organization)
        obj = serializer.save(assigned_by=request.user)
        return Response(
            success_payload(
                message="Employee shift assignment created successfully.",
                data=self.get_serializer(obj).data,
            ),
            status=status.HTTP_201_CREATED,
        )


class EmployeeShiftAssignmentDetailView(
    _OrgScopedConfigMixin, generics.RetrieveUpdateDestroyAPIView
):
    org_lookup = "employee__organization_id"
    queryset = EmployeeShiftAssignment.objects.select_related(
        "employee", "shift", "assigned_by"
    ).all()
    serializer_class = EmployeeShiftAssignmentSerializer
    lookup_field = "uuid"

    def retrieve(self, request, *args, **kwargs):
        return Response(
            success_payload(
                message="Employee shift assignment retrieved successfully.",
                data=self.get_serializer(self.get_object()).data,
            ),
            status=status.HTTP_200_OK,
        )

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(
            instance, data=request.data, partial=kwargs.pop("partial", False)
        )
        serializer.is_valid(raise_exception=True)
        employee = serializer.validated_data.get("employee", instance.employee)
        enforce_organization_write_scope(request.user, employee.organization)
        obj = serializer.save()
        return Response(
            success_payload(
                message="Employee shift assignment updated successfully.",
                data=self.get_serializer(obj).data,
            ),
            status=status.HTTP_200_OK,
        )

    def destroy(self, request, *args, **kwargs):
        self.get_object().delete()
        return Response(
            success_payload(
                message="Employee shift assignment deleted successfully.",
                data=None,
            ),
            status=status.HTTP_200_OK,
        )

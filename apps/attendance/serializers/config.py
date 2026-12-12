from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.attendance.models import (
    DesignationShiftAssignment,
    EmployeeShiftAssignment,
    OrganizationAttendanceConfig,
    OrganizationHoliday,
    Shift,
)
from apps.designations.models import Designation
from apps.employees.models import Employee
from apps.organization.models import Organization


class ShiftSerializer(serializers.ModelSerializer):
    organization_uuid = serializers.SlugRelatedField(
        source="organization",
        slug_field="uuid",
        queryset=Organization.objects.all(),
        required=False,
    )
    organization_name = serializers.CharField(
        source="organization.name",
        read_only=True,
    )
    is_overnight = serializers.BooleanField(read_only=True)

    class Meta:
        model = Shift
        fields = [
            "uuid",
            "organization_uuid",
            "organization_name",
            "name",
            "code",
            "start_time",
            "end_time",
            "grace_period_minutes",
            "is_overnight",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["uuid", "organization_name", "is_overnight", "created_at", "updated_at"]

    def validate(self, attrs):
        request = self.context.get("request")
        fallback_org = getattr(self.instance, "organization", None) or (
            getattr(request.user, "organization", None) if request else None
        )
        organization = attrs.get("organization") or fallback_org
        if not organization:
            raise serializers.ValidationError(
                {"organization_uuid": "Organization is required."}
            )
        attrs["organization"] = organization
        code = attrs.get("code", getattr(self.instance, "code", None))
        if organization and code:
            qs = Shift.objects.filter(organization=organization, code=code)
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError(
                    {"code": "Shift code already exists for this organization."}
                )
        return attrs


class OrganizationAttendanceConfigSerializer(serializers.ModelSerializer):
    organization_uuid = serializers.SlugRelatedField(
        source="organization",
        slug_field="uuid",
        queryset=Organization.objects.all(),
        required=False,
    )
    organization_name = serializers.CharField(
        source="organization.name",
        read_only=True,
    )
    default_shift_uuid = serializers.SlugRelatedField(
        source="default_shift",
        slug_field="uuid",
        queryset=Shift.objects.all(),
    )
    default_shift_name = serializers.CharField(
        source="default_shift.name",
        read_only=True,
    )

    class Meta:
        model = OrganizationAttendanceConfig
        fields = [
            "uuid",
            "organization_uuid",
            "organization_name",
            "timezone",
            "working_days",
            "default_shift_uuid",
            "default_shift_name",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "uuid",
            "organization_name",
            "default_shift_name",
            "created_at",
            "updated_at",
        ]

    def validate(self, attrs):
        request = self.context.get("request")
        fallback_org = getattr(self.instance, "organization", None) or (
            getattr(request.user, "organization", None) if request else None
        )
        org = attrs.get("organization") or fallback_org
        if not org:
            raise serializers.ValidationError(
                {"organization_uuid": "Organization is required."}
            )
        attrs["organization"] = org

        dup_qs = OrganizationAttendanceConfig.all_objects.filter(organization=org)
        if self.instance:
            dup_qs = dup_qs.exclude(pk=self.instance.pk)
        if dup_qs.exists():
            raise serializers.ValidationError(
                {
                    "organization_uuid": (
                        "Attendance configuration already exists for this organization."
                    )
                }
            )

        default_shift = attrs.get(
            "default_shift", getattr(self.instance, "default_shift", None)
        )
        if org and default_shift and default_shift.organization_id != org.id:
            raise serializers.ValidationError(
                {"default_shift_uuid": "Default shift must belong to the selected organization."}
            )
        instance = OrganizationAttendanceConfig(
            pk=getattr(self.instance, "pk", None),
            organization=org,
            timezone=attrs.get("timezone", getattr(self.instance, "timezone", "Asia/Kolkata")),
            working_days=attrs.get("working_days", getattr(self.instance, "working_days", [])),
            default_shift=default_shift,
            is_active=attrs.get("is_active", getattr(self.instance, "is_active", True)),
        )
        try:
            instance.clean()
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.message_dict)
        return attrs


class OrganizationHolidaySerializer(serializers.ModelSerializer):
    organization_uuid = serializers.SlugRelatedField(
        source="organization",
        slug_field="uuid",
        queryset=Organization.objects.all(),
    )

    class Meta:
        model = OrganizationHoliday
        fields = [
            "uuid",
            "organization_uuid",
            "name",
            "holiday_date",
            "description",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["uuid", "created_at", "updated_at"]

    def validate(self, attrs):
        org = attrs.get("organization", getattr(self.instance, "organization", None))
        holiday_date = attrs.get("holiday_date", getattr(self.instance, "holiday_date", None))
        if org and holiday_date:
            qs = OrganizationHoliday.objects.filter(
                organization=org,
                holiday_date=holiday_date,
            )
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError(
                    {"holiday_date": "Holiday already exists for this organization on this date."}
                )
        return attrs


class DesignationShiftAssignmentSerializer(serializers.ModelSerializer):
    organization_uuid = serializers.SlugRelatedField(
        source="organization",
        slug_field="uuid",
        queryset=Organization.objects.all(),
    )
    designation_uuid = serializers.SlugRelatedField(
        source="designation",
        slug_field="uuid",
        queryset=Designation.objects.all(),
    )
    designation_name = serializers.CharField(source="designation.name", read_only=True)
    shift_uuid = serializers.SlugRelatedField(
        source="shift",
        slug_field="uuid",
        queryset=Shift.objects.all(),
    )
    shift_name = serializers.CharField(source="shift.name", read_only=True)

    class Meta:
        model = DesignationShiftAssignment
        fields = [
            "uuid",
            "organization_uuid",
            "designation_uuid",
            "designation_name",
            "shift_uuid",
            "shift_name",
            "effective_from",
            "effective_to",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["uuid", "designation_name", "shift_name", "created_at", "updated_at"]

    def validate(self, attrs):
        instance = DesignationShiftAssignment(
            pk=getattr(self.instance, "pk", None),
            organization=attrs.get("organization", getattr(self.instance, "organization", None)),
            designation=attrs.get("designation", getattr(self.instance, "designation", None)),
            shift=attrs.get("shift", getattr(self.instance, "shift", None)),
            effective_from=attrs.get("effective_from", getattr(self.instance, "effective_from", None)),
            effective_to=attrs.get("effective_to", getattr(self.instance, "effective_to", None)),
            is_active=attrs.get("is_active", getattr(self.instance, "is_active", True)),
        )
        try:
            instance.clean()
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.message_dict)
        return attrs


class EmployeeShiftAssignmentSerializer(serializers.ModelSerializer):
    employee_uuid = serializers.SlugRelatedField(
        source="employee",
        slug_field="uuid",
        queryset=Employee.objects.all(),
    )
    employee_code = serializers.CharField(source="employee.employee_code", read_only=True)
    employee_name = serializers.CharField(source="employee.full_name", read_only=True)
    shift_uuid = serializers.SlugRelatedField(
        source="shift",
        slug_field="uuid",
        queryset=Shift.objects.all(),
    )
    shift_name = serializers.CharField(source="shift.name", read_only=True)

    class Meta:
        model = EmployeeShiftAssignment
        fields = [
            "uuid",
            "employee_uuid",
            "employee_code",
            "employee_name",
            "shift_uuid",
            "shift_name",
            "effective_from",
            "effective_to",
            "remarks",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "uuid",
            "employee_code",
            "employee_name",
            "shift_name",
            "created_at",
            "updated_at",
        ]

    def validate(self, attrs):
        user = self.context["request"].user
        instance = EmployeeShiftAssignment(
            pk=getattr(self.instance, "pk", None),
            employee=attrs.get("employee", getattr(self.instance, "employee", None)),
            shift=attrs.get("shift", getattr(self.instance, "shift", None)),
            effective_from=attrs.get("effective_from", getattr(self.instance, "effective_from", None)),
            effective_to=attrs.get("effective_to", getattr(self.instance, "effective_to", None)),
            assigned_by=getattr(self.instance, "assigned_by", user),
            is_active=attrs.get("is_active", getattr(self.instance, "is_active", True)),
        )
        try:
            instance.clean()
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.message_dict)
        return attrs

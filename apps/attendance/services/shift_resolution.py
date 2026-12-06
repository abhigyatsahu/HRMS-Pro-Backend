
from django.core.exceptions import ValidationError
from django.db.models import Q

from apps.attendance.models import (
    Shift,
    OrganizationAttendanceConfig,
    DesignationShiftAssignment,
    EmployeeShiftAssignment,
)


class ShiftResolutionService:
    """
    Resolves the applicable shift for an employee on a given date.

    Precedence:
        1. Employee-specific assignment
        2. Designation-specific assignment
        3. Organization default shift
    """

    @staticmethod
    def resolve_shift(*, employee, attendance_date):
        """
        Returns the resolved Shift instance.
        """

        result = ShiftResolutionService.resolve_shift_details(
            employee=employee,
            attendance_date=attendance_date,
        )

        return result["shift"]

    @staticmethod
    def resolve_shift_details(*, employee, attendance_date):
        """
        Returns the shift along with its assignment source.

        Example:
        {
            "shift": <Shift instance>,
            "source": "EMPLOYEE",
            "assignment": <EmployeeShiftAssignment instance>
        }
        """

        if not employee.organization_id:
            raise ValidationError(
                "Employee is not associated with an organization."
            )

        if employee.is_deleted or not employee.is_active:
            raise ValidationError(
                "Cannot resolve a shift for an inactive or deleted employee."
            )

        # ---------------------------------------------------------
        # 1. Employee-specific override
        # ---------------------------------------------------------

        employee_assignment = (
            EmployeeShiftAssignment.objects
            .filter(
                employee=employee,
                is_active=True,
                effective_from__lte=attendance_date,
            )
            .filter(
                Q(effective_to__isnull=True)
                | Q(effective_to__gte=attendance_date)
            )
            .select_related("shift")
            .order_by("-effective_from")
            .first()
        )

        if employee_assignment:
            ShiftResolutionService._validate_shift(
                shift=employee_assignment.shift,
                organization_id=employee.organization_id,
            )

            return {
                "shift": employee_assignment.shift,
                "source": "EMPLOYEE",
                "assignment": employee_assignment,
            }

        # ---------------------------------------------------------
        # 2. Designation-specific assignment
        # ---------------------------------------------------------

        if employee.designation_id:
            designation_assignment = (
                DesignationShiftAssignment.objects
                .filter(
                    organization_id=employee.organization_id,
                    designation_id=employee.designation_id,
                    is_active=True,
                    effective_from__lte=attendance_date,
                )
                .filter(
                    Q(effective_to__isnull=True)
                    | Q(effective_to__gte=attendance_date)
                )
                .select_related("shift", "designation")
                .order_by("-effective_from")
                .first()
            )

            if designation_assignment:
                ShiftResolutionService._validate_shift(
                    shift=designation_assignment.shift,
                    organization_id=employee.organization_id,
                )

                return {
                    "shift": designation_assignment.shift,
                    "source": "DESIGNATION",
                    "assignment": designation_assignment,
                }

        # ---------------------------------------------------------
        # 3. Organization default shift
        # ---------------------------------------------------------

        config = (
            OrganizationAttendanceConfig.objects
            .filter(
                organization_id=employee.organization_id,
                is_active=True,
            )
            .select_related("default_shift")
            .first()
        )

        if not config:
            raise ValidationError(
                "Active attendance configuration was not found "
                "for the employee's organization."
            )

        ShiftResolutionService._validate_shift(
            shift=config.default_shift,
            organization_id=employee.organization_id,
        )

        return {
            "shift": config.default_shift,
            "source": "ORGANIZATION",
            "assignment": config,
        }

    @staticmethod
    def _validate_shift(*, shift, organization_id):
        """
        Validates that a resolved shift is active and belongs
        to the employee's organization.
        """

        if shift.is_deleted or not shift.is_active:
            raise ValidationError(
                "The assigned shift is inactive or deleted."
            )

        if shift.organization_id != organization_id:
            raise ValidationError(
                "The assigned shift belongs to another organization."
            )

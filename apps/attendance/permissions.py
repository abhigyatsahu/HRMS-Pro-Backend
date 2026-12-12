
from django.db.models import Q
from rest_framework.exceptions import PermissionDenied

from apps.attendance.models import Attendance
from apps.employees.models import Employee


SUPER_ADMIN = "SUPER_ADMIN"
ADMIN = "ADMIN"
HR_MANAGER = "HR_MANAGER"
MANAGER = "MANAGER"
EMPLOYEE = "EMPLOYEE"


def get_linked_employee(user):
    """
    Return the employee profile linked to the authenticated user.
    """
    return Employee.objects.filter(user=user).first()



def get_attendance_queryset(user, include_deleted=False):
    """
    Return attendance records accessible to the authenticated user.

    SUPER_ADMIN: All organizations
    ADMIN / HR_MANAGER: Their organization
    MANAGER: Own attendance + direct reports
    EMPLOYEE: Own attendance only
    """
    queryset = (
        Attendance.all_objects
        if include_deleted
        else Attendance.objects
    )

    role = user.role

    if role == SUPER_ADMIN:
        return queryset.select_related("employee", "shift")

    if not user.organization_id:
        raise PermissionDenied(
            "User is not associated with an organization."
        )

    if role in [ADMIN, HR_MANAGER]:
        return queryset.filter(
            employee__organization_id=user.organization_id
        ).select_related("employee", "shift")

    if role == MANAGER:
        manager_employee = get_linked_employee(user)

        if manager_employee is None:
            raise PermissionDenied(
                "Manager employee profile is not configured."
            )

        if manager_employee.organization_id != user.organization_id:
            raise PermissionDenied(
                "Manager employee profile does not belong to the user's organization."
            )

        return queryset.filter(
            employee__organization_id=user.organization_id
        ).filter(
            Q(employee_id=manager_employee.id)
            | Q(employee__reporting_manager_id=manager_employee.id)
        ).select_related("employee", "shift")

    if role == EMPLOYEE:
        employee = get_linked_employee(user)

        if employee is None:
            raise PermissionDenied(
                "Employee profile is not configured."
            )

        if employee.organization_id != user.organization_id:
            raise PermissionDenied(
                "Employee profile does not belong to the user's organization."
            )

        return queryset.filter(
            employee_id=employee.id,
            employee__organization_id=user.organization_id,
        ).select_related("employee", "shift")

    raise PermissionDenied(
        "You do not have permission to access attendance."
    )



def can_manage_employee(user, employee):
    """
    Check whether the user can manually create, update,
    delete, or restore attendance for the given employee.

    MANAGER can manage direct reports, not their own record.
    EMPLOYEE cannot manually manage attendance records.
    """
    role = user.role

    if role == SUPER_ADMIN:
        return True

    if not user.organization_id:
        return False

    if employee.organization_id != user.organization_id:
        return False

    if role in [ADMIN, HR_MANAGER]:
        return True

    if role == MANAGER:
        manager_employee = get_linked_employee(user)

        if manager_employee is None:
            return False

        return (
            manager_employee.organization_id == user.organization_id
            and employee.reporting_manager_id == manager_employee.id
        )

    return False


def can_perform_self_attendance(user, employee):
    """
    Check whether the user can perform check-in/check-out
    for the linked employee.

    EMPLOYEE: Own attendance only.
    MANAGER: Own attendance or direct reports.
    ADMIN / HR_MANAGER: Any employee in their organization.
    SUPER_ADMIN: Any employee.
    """
    role = user.role

    if role == SUPER_ADMIN:
        return True

    if not user.organization_id:
        return False

    if employee.organization_id != user.organization_id:
        return False

    if role in [ADMIN, HR_MANAGER]:
        return True

    linked_employee = get_linked_employee(user)

    if linked_employee is None:
        return False

    if linked_employee.organization_id != user.organization_id:
        return False

    if role == EMPLOYEE:
        return employee.id == linked_employee.id

    if role == MANAGER:
        return (
            employee.id == linked_employee.id
            or employee.reporting_manager_id == linked_employee.id
        )

    return False

from datetime import date, time

from django.contrib.auth import get_user_model

from apps.attendance.models import (
    Attendance,
    Shift,
    OrganizationAttendanceConfig,
    DesignationShiftAssignment,
    EmployeeShiftAssignment,
)

from apps.departments.models import Department
from apps.designations.models import Designation
from apps.employees.models import Employee
from apps.organization.models import Branch, Organization

User = get_user_model()



def create_organization(
    code="ATT-ORG",
    name="Attendance Test Organization",
):
    return Organization.objects.create(
        code=code,
        name=name,
    )


def create_branch(
    organization,
    code="ATT-BR",
    name="Attendance Test Branch",
):
    return Branch.objects.create(
        organization=organization,
        code=code,
        name=name,
    )


def create_department(
    organization,
    code="ATT-DEP",
    name="Attendance Test Department",
):
    return Department.objects.create(
        organization=organization,
        code=code,
        name=name,
    )


def create_designation(
    organization,
    code="ATT-DES",
    name="Attendance Test Designation",
    level=1,
):
    return Designation.objects.create(
        organization=organization,
        code=code,
        name=name,
        level=level,
    )

def create_test_user(
    organization,
    email="attendance.admin@test.com",
    role="ADMIN",
):
    return User.objects.create_user(
        username=email,
        email=email,
        password="TestPassword@123",
        role=role,
        organization=organization,
    )

def create_employee(
    organization,
    branch,
    department,
    designation,
    employee_code="ATT001",
    first_name="Attendance",
    last_name="Employee",
    **overrides,
):
    defaults = {
        "employee_code": employee_code,
        "first_name": first_name,
        "middle_name": "",
        "last_name": last_name,
        "date_of_birth": None,
        "gender": "",
        "blood_group": "",
        "personal_email": "",
        "work_email": "",
        "phone": "",
        "alternate_phone": "",
        "address": "",
        "city": "",
        "state": "",
        "country": "India",
        "postal_code": "",
        "organization": organization,
        "branch": branch,
        "department": department,
        "designation": designation,
        "joining_date": date(2026, 1, 1),
        "confirmation_date": None,
        "employment_type": "FULL TIME",
        "employment_status": "ACTIVE",
        "reporting_manager": None,
        "is_active": True,
    }

    defaults.update(overrides)

    return Employee.objects.create(**defaults)


def create_attendance(
    employee,
    attendance_date=date(2026, 1, 1),
    **overrides,
):
    defaults = {
        "employee": employee,
        "attendance_date": attendance_date,
        "check_in": None,
        "check_out": None,
        "status": "PRESENT",
        "work_duration": None,
        "is_late": False,
        "is_early_checkout": False,
        "remarks": "",
    }

    defaults.update(overrides)

    return Attendance.objects.create(**defaults)


def create_shift(
    organization,
    code="GENERAL",
    name="General Shift",
    start_time=None,
    end_time=None,
    **overrides,
):

    defaults = {
        "organization": organization,
        "code": code,
        "name": name,
        "start_time": start_time or time(9, 0),
        "end_time": end_time or time(18, 0),
        "grace_period_minutes": 15,
        "is_active": True,
    }

    defaults.update(overrides)

    return Shift.objects.create(**defaults)


def create_attendance_config(
    organization,
    default_shift,
    working_days=None,
    **overrides,
):
    defaults = {
        "organization": organization,
        "default_shift": default_shift,
        "timezone": "Asia/Kolkata",
        "working_days": (
            working_days
            if working_days is not None
            else ["MON", "TUE", "WED", "THU", "FRI"]
        ),
        "is_active": True,
    }

    defaults.update(overrides)

    return OrganizationAttendanceConfig.objects.create(**defaults)


def create_designation_shift_assignment(
    organization,
    designation,
    shift,
    effective_from=date(2026, 1, 1),
    effective_to=None,
    **overrides,
):
    defaults = {
        "organization": organization,
        "designation": designation,
        "shift": shift,
        "effective_from": effective_from,
        "effective_to": effective_to,
        "is_active": True,
    }

    defaults.update(overrides)

    assignment = DesignationShiftAssignment(**defaults)
    assignment.full_clean()
    assignment.save()

    return assignment

def create_employee_shift_assignment(
    employee,
    shift,
    assigned_by,
    effective_from=date(2026, 1, 1),
    effective_to=None,
    **overrides,
):
    defaults = {
        "employee": employee,
        "shift": shift,
        "assigned_by": assigned_by,
        "effective_from": effective_from,
        "effective_to": effective_to,
        "remarks": "",
        "is_active": True,
    }

    defaults.update(overrides)

    assignment = EmployeeShiftAssignment(**defaults)
    assignment.full_clean()
    assignment.save()

    return assignment



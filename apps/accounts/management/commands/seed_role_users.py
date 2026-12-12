from datetime import date, time

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import User
from apps.attendance.models import OrganizationAttendanceConfig, Shift
from apps.departments.models import Department
from apps.designations.models import Designation
from apps.employees.models import Employee
from apps.organization.models import Branch, Organization


class Command(BaseCommand):
    help = "Create user accounts for all HRMS roles (SUPER_ADMIN, ADMIN, HR_MANAGER, MANAGER, EMPLOYEE)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--password",
            default="Hrms@12345",
            help="Password for newly created role accounts (default: Hrms@12345).",
        )
        parser.add_argument(
            "--org-code",
            default="ABC",
            help="Organization code to attach organization-scoped roles (default: ABC).",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        password = options["password"]
        org_code = options["org_code"]

        organization = Organization.objects.filter(code=org_code, is_active=True).first()
        if organization is None:
            organization = Organization.objects.filter(is_active=True).order_by("id").first()
        if organization is None:
            organization = Organization.objects.create(
                name="ABC Technologies",
                code=org_code,
                email="info@abctech.example.com",
                country="India",
                is_active=True,
            )

        branch, _ = Branch.objects.get_or_create(
            organization=organization,
            code="HQ",
            defaults={
                "name": "Head Office",
                "city": "Bengaluru",
                "state": "Karnataka",
                "country": "India",
                "is_active": True,
            },
        )
        department, _ = Department.objects.get_or_create(
            organization=organization,
            code="ENG",
            defaults={
                "name": "Engineering",
                "description": "Engineering Department",
                "is_active": True,
            },
        )
        mgr_desig, _ = Designation.objects.get_or_create(
            organization=organization,
            code="EM",
            defaults={
                "name": "Engineering Manager",
                "level": 3,
                "is_active": True,
            },
        )
        emp_desig, _ = Designation.objects.get_or_create(
            organization=organization,
            code="SWE",
            defaults={
                "name": "Software Engineer",
                "level": 1,
                "is_active": True,
            },
        )

        role_specs = [
            {
                "username": "superadmin",
                "email": "superadmin@hrms.local",
                "first_name": "Super",
                "last_name": "Admin",
                "role": User.Role.SUPER_ADMIN,
                "organization": None,
                "is_staff": True,
                "is_superuser": True,
            },
            {
                "username": "orgadmin",
                "email": "admin@hrms.local",
                "first_name": "Org",
                "last_name": "Admin",
                "role": User.Role.ADMIN,
                "organization": organization,
                "is_staff": False,
                "is_superuser": False,
            },
            {
                "username": "hrmanager",
                "email": "hr@hrms.local",
                "first_name": "HR",
                "last_name": "Manager",
                "role": User.Role.HR_MANAGER,
                "organization": organization,
                "is_staff": False,
                "is_superuser": False,
            },
            {
                "username": "teammanager",
                "email": "manager@hrms.local",
                "first_name": "Team",
                "last_name": "Manager",
                "role": User.Role.MANAGER,
                "organization": organization,
                "is_staff": False,
                "is_superuser": False,
            },
            {
                "username": "employee1",
                "email": "employee@hrms.local",
                "first_name": "Default",
                "last_name": "Employee",
                "role": User.Role.EMPLOYEE,
                "organization": organization,
                "is_staff": False,
                "is_superuser": False,
            },
        ]

        created_users = {}
        for spec in role_specs:
            user = User.objects.filter(email=spec["email"]).first()
            if user is None:
                user = User.objects.create_user(
                    username=spec["username"],
                    email=spec["email"],
                    password=password,
                    first_name=spec["first_name"],
                    last_name=spec["last_name"],
                    role=spec["role"],
                    organization=spec["organization"],
                    is_staff=spec["is_staff"],
                    is_superuser=spec["is_superuser"],
                    is_email_verified=True,
                )
                self.stdout.write(
                    self.style.SUCCESS(f"Created {spec['role']}: {user.email}")
                )
            else:
                self.stdout.write(f"Exists {spec['role']}: {user.email}")
            created_users[spec["role"]] = user

        # Link Employee profiles for MANAGER and EMPLOYEE so Attendance/Leaves/Payroll self-service work immediately.
        manager_user = created_users[User.Role.MANAGER]
        manager_emp, _ = Employee.objects.get_or_create(
            organization=organization,
            employee_code="MGR-001",
            defaults={
                "user": manager_user,
                "first_name": manager_user.first_name,
                "last_name": manager_user.last_name,
                "work_email": manager_user.email,
                "branch": branch,
                "department": department,
                "designation": mgr_desig,
                "joining_date": date(2025, 1, 1),
                "employment_type": "FULL TIME",
                "employment_status": "ACTIVE",
                "is_active": True,
            },
        )
        if manager_emp.user_id is None:
            manager_emp.user = manager_user
            manager_emp.save(update_fields=["user", "updated_at"])

        employee_user = created_users[User.Role.EMPLOYEE]
        emp_profile, _ = Employee.objects.get_or_create(
            organization=organization,
            employee_code="EMP-001",
            defaults={
                "user": employee_user,
                "first_name": employee_user.first_name,
                "last_name": employee_user.last_name,
                "work_email": employee_user.email,
                "branch": branch,
                "department": department,
                "designation": emp_desig,
                "reporting_manager": manager_emp,
                "joining_date": date(2025, 2, 1),
                "employment_type": "FULL TIME",
                "employment_status": "ACTIVE",
                "is_active": True,
            },
        )
        if emp_profile.user_id is None:
            emp_profile.user = employee_user
            emp_profile.save(update_fields=["user", "updated_at"])

        default_shift = (
            Shift.objects.filter(organization=organization, is_active=True)
            .order_by("id")
            .first()
        )
        if default_shift is None:
            default_shift = Shift.objects.create(
                organization=organization,
                name="General",
                code="GEN",
                start_time=time(9, 0),
                end_time=time(18, 0),
                grace_period_minutes=15,
                is_active=True,
            )

        OrganizationAttendanceConfig.objects.get_or_create(
            organization=organization,
            defaults={
                "timezone": "Asia/Kolkata",
                "working_days": ["MON", "TUE", "WED", "THU", "FRI"],
                "default_shift": default_shift,
                "is_active": True,
            },
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"Attendance config ready for {organization.name} (default shift: {default_shift.name})"
            )
        )

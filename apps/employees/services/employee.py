from django.db import transaction

from apps.common.exceptions import DuplicateResourceException
from apps.employees.models import Employee


class EmployeeService:

    @staticmethod
    @transaction.atomic
    def create_employee(*, validated_data):
        """
        Create a new employee.
        """
        organization = validated_data.get("organization")
        employee_code = validated_data.get("employee_code")
        if (
            organization
            and employee_code
            and Employee.objects.filter(
                organization=organization,
                employee_code=employee_code,
            ).exists()
        ):
            raise DuplicateResourceException(
                f"Employee code '{employee_code}' already exists for this organization."
            )

        employee = Employee.objects.create(
            **validated_data
        )

        return employee

    @staticmethod
    @transaction.atomic
    def update_employee(
        *,
        employee,
        validated_data,
    ):
        """
        Update an existing employee.
        """
        target_org = validated_data.get("organization", employee.organization)
        target_code = validated_data.get("employee_code", employee.employee_code)
        if (
            Employee.objects.filter(
                organization=target_org,
                employee_code=target_code,
            )
            .exclude(pk=employee.pk)
            .exists()
        ):
            raise DuplicateResourceException(
                f"Employee code '{target_code}' already exists for this organization."
            )

        for field, value in validated_data.items():
            setattr(
                employee,
                field,
                value,
            )

        employee.save()

        return employee

    @staticmethod
    @transaction.atomic
    def delete_employee(*, employee):
        """
        Soft delete an employee.
        """

        employee.delete()

        return employee

    @staticmethod
    @transaction.atomic
    def restore_employee(*, employee):
        """
        Restore a soft-deleted employee.
        """
        if (
            Employee.objects.filter(
                organization=employee.organization,
                employee_code=employee.employee_code,
            )
            .exclude(pk=employee.pk)
            .exists()
        ):
            raise DuplicateResourceException(
                f"Employee code '{employee.employee_code}' already exists for this organization."
            )

        employee.restore()

        return employee

    @staticmethod
    @transaction.atomic
    def activate_employee(*, employee):
        """
        Activate an employee.
        """

        employee.is_active = True
        employee.employment_status = "ACTIVE"
        employee.save(
            update_fields=[
                "is_active",
                "employment_status",
                "updated_at",
            ]
        )

        return employee

    @staticmethod
    @transaction.atomic
    def deactivate_employee(*, employee):
        """
        Deactivate an employee.
        """

        employee.is_active = False
        employee.employment_status = "INACTIVE"
        employee.save(
            update_fields=[
                "is_active",
                "employment_status",
                "updated_at",
            ]
        )

        return employee
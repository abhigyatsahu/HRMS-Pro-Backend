from apps.core.querysets.soft_delete import SoftDeleteQuerySet


class LeaveQuerySet(SoftDeleteQuerySet):
    def for_employee(self, employee):
        return self.filter(employee=employee)

    def for_organization(self, organization):
        return self.filter(employee__organization=organization)

    def for_status(self, status):
        return self.filter(status=status)

    def for_leave_type(self, leave_type):
        return self.filter(leave_type=leave_type)

    def for_date(self, date):
        return self.filter(
            start_date__lte=date,
            end_date__gte=date,
        )

    def for_date_range(self, start_date, end_date):
        return self.filter(
            start_date__lte=end_date,
            end_date__gte=start_date,
        )

    def pending(self):
        return self.filter(status="PENDING")

    def approved(self):
        return self.filter(status="APPROVED")

    def rejected(self):
        return self.filter(status="REJECTED")

    def cancelled(self):
        return self.filter(status="CANCELLED")
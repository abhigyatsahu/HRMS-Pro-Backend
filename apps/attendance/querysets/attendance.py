from apps.core.querysets.soft_delete import SoftDeleteQuerySet


class AttendanceQuerySet(SoftDeleteQuerySet):

    def for_employee(self, employee):
        return self.filter(employee=employee)

    def for_organization(self, organization):
        return self.filter(
            employee__organization=organization
        )

    def for_date(self, attendance_date):
        return self.filter(attendance_date=attendance_date)

    def for_date_range(self, start_date, end_date):
        return self.filter(
            attendance_date__range=(start_date, end_date)
        )

    def by_status(self, status):
        return self.filter(status=status)

    def present(self):
        return self.filter(status="PRESENT")

    def absent(self):
        return self.filter(status="ABSENT")

    def on_leave(self):
        return self.filter(status="ON_LEAVE")

    def late(self):
        return self.filter(is_late=True)

    def early_checkout(self):
        return self.filter(is_early_checkout=True)


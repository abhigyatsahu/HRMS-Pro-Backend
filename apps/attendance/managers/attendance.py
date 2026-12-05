from django.db import models

from apps.attendance.querysets.attendance import AttendanceQuerySet


class AttendanceManager(
    models.Manager.from_queryset(AttendanceQuerySet)
):
    def get_queryset(self):
        return super().get_queryset().not_deleted()
from django.db import models

from apps.leaves.querysets.leaves import LeaveQuerySet


class LeaveManager(
    models.Manager.from_queryset(LeaveQuerySet)
):
    def get_queryset(self):
        return super().get_queryset().not_deleted()
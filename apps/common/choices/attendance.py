from django.db import models

class AttendanceStatusChoices(models.TextChoices):
    PRESENT = "PRESENT", "Present"
    ABSENT = "ABSENT", "Absent"
    HALF_DAY = "HALF_DAY", "Half Day"
    ON_LEAVE = "ON_LEAVE", "On Leave"
    HOLIDAY = "HOLIDAY", "Holiday"
    WEEK_OFF = "WEEK_OFF", "Week Off"
    WORK_FROM_HOME = "WORK_FROM_HOME", "Work From Home"
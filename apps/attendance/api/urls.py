from django.urls import path

from apps.attendance.api.views import (
    AttendanceCheckInView,
    AttendanceCheckOutView,
    AttendanceDetailView,
    AttendanceListCreateView,
    AttendanceRestoreView,
)

urlpatterns = [
    path(
        "",
        AttendanceListCreateView.as_view(),
        name="attendance-list-create",
    ),
    path(
        "<uuid:uuid>/",
        AttendanceDetailView.as_view(),
        name="attendance-detail",
    ),
    path(
        "<uuid:uuid>/restore/",
        AttendanceRestoreView.as_view(),
        name="attendance-restore",
    ),
    path(
        "check-in/",
        AttendanceCheckInView.as_view(),
        name="attendance-check-in",
    ),
    path(
        "check-out/",
        AttendanceCheckOutView.as_view(),
        name="attendance-check-out",
    ),
]
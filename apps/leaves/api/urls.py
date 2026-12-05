from django.urls import path

from apps.leaves.api.views import (
    LeaveApproveView,
    LeaveCancelView,
    LeaveDetailView,
    LeaveListCreateView,
    LeaveRestoreView,
    LeaveRejectView,
)

urlpatterns = [
    path(
        "",
        LeaveListCreateView.as_view(),
        name="leave-list-create",
    ),
    path(
        "<uuid:uuid>/",
        LeaveDetailView.as_view(),
        name="leave-detail",
    ),
    path(
        "<uuid:uuid>/restore/",
        LeaveRestoreView.as_view(),
        name="leave-restore",
    ),
    path(
        "<uuid:uuid>/cancel/",
        LeaveCancelView.as_view(),
        name="leave-cancel",
    ),
    path(
        "<uuid:uuid>/approve/",
        LeaveApproveView.as_view(),
        name="leave-approve",
    ),
    path(
        "<uuid:uuid>/reject/",
        LeaveRejectView.as_view(),
        name="leave-reject",
    ),
]
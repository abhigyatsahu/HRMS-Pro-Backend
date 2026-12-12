from django.urls import path

from .views import (
    ManualNotificationCreateView,
    NotificationDetailView,
    NotificationListView,
    NotificationMarkAllReadView,
    NotificationMarkReadView,
    NotificationUnreadCountView,
)

urlpatterns = [
    path(
        "",
        NotificationListView.as_view(),
        name="notification-list",
    ),
    path(
        "unread-count/",
        NotificationUnreadCountView.as_view(),
        name="notification-unread-count",
    ),
    path(
        "create/",
        ManualNotificationCreateView.as_view(),
        name="notification-create",
    ),
    path(
        "mark-all-read/",
        NotificationMarkAllReadView.as_view(),
        name="notification-mark-all-read",
    ),
    path(
        "<uuid:uuid>/",
        NotificationDetailView.as_view(),
        name="notification-detail",
    ),
    path(
        "<uuid:uuid>/mark-read/",
        NotificationMarkReadView.as_view(),
        name="notification-mark-read",
    ),
]

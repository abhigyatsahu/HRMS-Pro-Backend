from django.urls import path

from apps.documents.views import (
    EmployeeDocumentDetailView,
    EmployeeDocumentDownloadView,
    EmployeeDocumentListCreateView,
)

urlpatterns = [
    path(
        "",
        EmployeeDocumentListCreateView.as_view(),
        name="document-list-create",
    ),
    path(
        "<uuid:uuid>/",
        EmployeeDocumentDetailView.as_view(),
        name="document-detail",
    ),
    path(
        "<uuid:uuid>/download/",
        EmployeeDocumentDownloadView.as_view(),
        name="document-download",
    ),
]

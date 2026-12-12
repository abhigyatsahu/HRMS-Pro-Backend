"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.contrib import admin
from django.urls import path, include
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularSwaggerView,
)

from apps.reports.views import DashboardAnalyticsView

urlpatterns = [
    path(
        "api/auth/",
        include("apps.accounts.api.urls"),
    ),
    path(
        "api/v1/organizations/",
        include(
            "apps.organization.api.urls"
        ),
    ),
    path(
        "api/v1/departments/",
        include(
            "apps.departments.api.urls"
        ),
    ),
    path(
        "api/v1/designations/",
        include(
            "apps.designations.api.urls"
        ),
    ),
    path(
        "api/employees/",
        include(
            "apps.employees.api.urls"
        ),
    ),
    path(
        "api/attendance/",
        include("apps.attendance.api.urls"),
    ),
    path("api/leaves/", include("apps.leaves.api.urls")),
    path(
        "api/notifications/",
        include("apps.notifications.urls"),
    ),
    path(
        "api/payroll/",
        include("apps.payroll.urls"),
    ),
    path(
        "api/documents/",
        include("apps.documents.urls"),
    ),
    path(
        "api/audit-logs/",
        include("apps.auditlogs.urls"),
    ),
    path(
        "api/reports/",
        include("apps.reports.urls"),
    ),
    path(
        "api/dashboard/stats/",
        DashboardAnalyticsView.as_view(),
        name="dashboard-stats",
    ),
    path("admin/", admin.site.urls),
    path(
        "api/schema/",
        SpectacularAPIView.as_view(),
        name="schema",
    ),

    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(
            url_name="schema",
        ),
        name="swagger-ui",
    ),
]

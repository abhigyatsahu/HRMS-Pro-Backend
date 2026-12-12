from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import status
from rest_framework.response import Response

from apps.common.utils.response import error_payload, success_payload
from apps.reports.serializers import AnalyticsFilterSerializer
from apps.reports.services import HRAnalyticsService
from apps.reports.views.base import (
    ADMIN_REPORT_ROLES,
    ALL_DASHBOARD_ROLES,
    ReportBaseView,
)


class DashboardAnalyticsView(ReportBaseView):
    allowed_roles = ALL_DASHBOARD_ROLES
    permission_error_message = (
        "You do not have permission to access dashboard analytics."
    )

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        org, _, err = self.resolve_scope(request)
        if err:
            return err

        filter_serializer = AnalyticsFilterSerializer(data=request.query_params)
        if not filter_serializer.is_valid():
            return Response(
                error_payload(
                    message="Invalid analytics filters.",
                    errors=filter_serializer.errors,
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        data = HRAnalyticsService.get_dashboard_overview(
            user=request.user,
            organization=org,
            reference_date=filter_serializer.validated_data.get("reference_date"),
        )
        return Response(
            success_payload(
                message="Dashboard analytics fetched successfully.",
                data=data,
            ),
            status=status.HTTP_200_OK,
        )


class HRTrendsAnalyticsView(ReportBaseView):
    allowed_roles = ADMIN_REPORT_ROLES
    permission_error_message = (
        "You do not have permission to access HR trend analytics."
    )

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        org, _, err = self.resolve_scope(request)
        if err:
            return err

        filter_serializer = AnalyticsFilterSerializer(data=request.query_params)
        if not filter_serializer.is_valid():
            return Response(
                error_payload(
                    message="Invalid analytics filters.",
                    errors=filter_serializer.errors,
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        data = HRAnalyticsService.get_monthly_trends(
            organization=org,
            year=filter_serializer.validated_data.get("year"),
        )
        return Response(
            success_payload(
                message="HR trend analytics fetched successfully.",
                data=data,
            ),
            status=status.HTTP_200_OK,
        )

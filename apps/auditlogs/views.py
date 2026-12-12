from datetime import date

from django.db.models import Q
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import ValidationError
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.auditlogs.models import AuditLog
from apps.auditlogs.serializers import AuditLogSerializer
from apps.common.permissions import RolePermission
from apps.common.utils import scope_queryset_to_organization
from apps.core.pagination.pagination import StandardPagination


class AuditLogReadPermission(RolePermission):
    allowed_roles = {
        User.Role.SUPER_ADMIN,
        User.Role.ADMIN,
    }


class AuditLogListView(APIView):
    permission_classes = [AuditLogReadPermission]
    pagination_class = StandardPagination

    @extend_schema(
        parameters=[
            OpenApiParameter(name="action", type=str, required=False),
            OpenApiParameter(name="resource_type", type=str, required=False),
            OpenApiParameter(name="start_date", type=str, required=False),
            OpenApiParameter(name="end_date", type=str, required=False),
            OpenApiParameter(name="search", type=str, required=False),
        ],
        responses={200: AuditLogSerializer(many=True)},
        summary="List Audit Logs",
    )
    def get(self, request):
        queryset = scope_queryset_to_organization(
            AuditLog.objects.select_related("organization", "actor").order_by(
                "-created_at"
            ),
            request.user,
            lookup="organization_id",
        )

        action = request.query_params.get("action")
        if action:
            queryset = queryset.filter(action=action)

        resource_type = request.query_params.get("resource_type")
        if resource_type:
            queryset = queryset.filter(resource_type=resource_type)

        start_date = request.query_params.get("start_date")
        if start_date:
            try:
                parsed_start = date.fromisoformat(start_date)
            except (ValueError, TypeError):
                raise ValidationError(
                    {"start_date": "Invalid start_date. Use YYYY-MM-DD."}
                )
            queryset = queryset.filter(created_at__date__gte=parsed_start)

        end_date = request.query_params.get("end_date")
        if end_date:
            try:
                parsed_end = date.fromisoformat(end_date)
            except (ValueError, TypeError):
                raise ValidationError(
                    {"end_date": "Invalid end_date. Use YYYY-MM-DD."}
                )
            queryset = queryset.filter(created_at__date__lte=parsed_end)

        search = request.query_params.get("search")
        if search:
            queryset = queryset.filter(
                Q(action__icontains=search)
                | Q(resource_type__icontains=search)
                | Q(resource_uuid__icontains=search)
                | Q(actor__email__icontains=search)
            )

        paginator = self.pagination_class()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = AuditLogSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)

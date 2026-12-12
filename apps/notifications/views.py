from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.common.utils.response import error_payload, success_payload
from apps.core.pagination.pagination import StandardPagination

from .models import Notification
from .serializers import (
    NotificationCreateSerializer,
    NotificationSerializer,
)
from .services import NotificationService


class NotificationListView(APIView):
    permission_classes = [IsAuthenticated]
    pagination_class = StandardPagination

    @extend_schema(
        parameters=[
            OpenApiParameter(name="is_read", type=bool, required=False),
            OpenApiParameter(name="notification_type", type=str, required=False),
        ],
        responses={200: NotificationSerializer(many=True)},
        summary="List Notifications",
    )
    def get(self, request):
        queryset = Notification.objects.filter(
            recipient=request.user,
            in_app_enabled=True,
        ).select_related("recipient", "organization")

        is_read = request.query_params.get("is_read")
        notification_type = request.query_params.get("notification_type")

        if is_read is not None:
            if is_read.lower() not in ("true", "false"):
                return Response(
                    error_payload(message="Invalid is_read value."),
                    status=status.HTTP_400_BAD_REQUEST,
                )

            queryset = queryset.filter(is_read=is_read.lower() == "true")

        if notification_type:
            queryset = queryset.filter(notification_type=notification_type)

        paginator = self.pagination_class()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = NotificationSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)


class NotificationUnreadCountView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={
            200: inline_serializer(
                name="NotificationUnreadCountResponse",
                fields={
                    "success": serializers.BooleanField(default=True),
                    "message": serializers.CharField(),
                    "data": inline_serializer(
                        name="NotificationUnreadCountData",
                        fields={"unread_count": serializers.IntegerField()},
                    ),
                },
            )
        },
        summary="Get Unread Notification Count",
    )
    def get(self, request):
        unread_count = Notification.objects.filter(
            recipient=request.user,
            in_app_enabled=True,
            is_read=False,
        ).count()
        return Response(
            success_payload(
                message="Unread notification count retrieved successfully.",
                data={"unread_count": unread_count},
            ),
            status=status.HTTP_200_OK,
        )


class NotificationDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get_object(self, request, uuid):
        return (
            Notification.objects.select_related("recipient", "organization")
            .filter(
                uuid=uuid,
                recipient=request.user,
                in_app_enabled=True,
            )
            .first()
        )

    @extend_schema(responses={200: NotificationSerializer}, summary="Retrieve Notification")
    def get(self, request, uuid):
        notification = self.get_object(request, uuid)

        if not notification:
            return Response(
                error_payload(message="Notification not found."),
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = NotificationSerializer(notification)

        return Response(
            success_payload(
                message="Notification retrieved successfully.",
                data=serializer.data,
            ),
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        responses={
            200: inline_serializer(
                name="NotificationDeleteResponse",
                fields={
                    "success": serializers.BooleanField(default=True),
                    "message": serializers.CharField(
                        default="Notification deleted successfully."
                    ),
                },
            )
        },
        summary="Delete Notification",
    )
    def delete(self, request, uuid):
        notification = self.get_object(request, uuid)

        if not notification:
            return Response(
                error_payload(message="Notification not found."),
                status=status.HTTP_404_NOT_FOUND,
            )

        notification.delete()
        return Response(
            success_payload(
                message="Notification deleted successfully.",
                data=None,
            ),
            status=status.HTTP_200_OK,
        )


class NotificationMarkReadView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=None,
        responses={200: NotificationSerializer},
        summary="Mark Notification Read",
    )
    def post(self, request, uuid):
        notification = (
            Notification.objects.select_related("recipient", "organization")
            .filter(
                uuid=uuid,
                recipient=request.user,
                in_app_enabled=True,
            )
            .first()
        )

        if not notification:
            return Response(
                error_payload(message="Notification not found."),
                status=status.HTTP_404_NOT_FOUND,
            )

        notification = NotificationService.mark_as_read(notification=notification)
        serializer = NotificationSerializer(notification)

        return Response(
            success_payload(
                message="Notification marked as read.",
                data=serializer.data,
            ),
            status=status.HTTP_200_OK,
        )


class NotificationMarkAllReadView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=None,
        responses={
            200: inline_serializer(
                name="NotificationMarkAllReadResponse",
                fields={
                    "success": serializers.BooleanField(default=True),
                    "message": serializers.CharField(),
                    "data": inline_serializer(
                        name="NotificationMarkAllReadData",
                        fields={"updated_count": serializers.IntegerField()},
                    ),
                },
            )
        },
        summary="Mark All Notifications Read",
    )
    def post(self, request):
        queryset = Notification.objects.filter(
            recipient=request.user,
            in_app_enabled=True,
            is_read=False,
        )

        updated_count = NotificationService.mark_all_as_read(queryset=queryset)

        return Response(
            success_payload(
                message="All notifications marked as read.",
                data={"updated_count": updated_count},
            ),
            status=status.HTTP_200_OK,
        )


class ManualNotificationCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=NotificationCreateSerializer,
        responses={201: NotificationSerializer(many=True)},
        summary="Create Manual Notification",
    )
    def post(self, request):
        if request.user.role not in [
            User.Role.SUPER_ADMIN,
            User.Role.ADMIN,
            User.Role.HR_MANAGER,
        ]:
            return Response(
                error_payload(
                    message="You do not have permission to send notifications."
                ),
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = NotificationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        recipient_uuids = serializer.validated_data["recipient_uuids"]

        recipients = User.objects.select_related("organization").filter(
            uuid__in=recipient_uuids,
            is_active=True,
        )

        if request.user.role != User.Role.SUPER_ADMIN:
            if not request.user.organization_id:
                return Response(
                    error_payload(
                        message="User is not associated with an organization."
                    ),
                    status=status.HTTP_403_FORBIDDEN,
                )

            recipients = recipients.filter(
                organization_id=request.user.organization_id
            )

        if recipients.count() != len(set(recipient_uuids)):
            return Response(
                error_payload(
                    message="One or more recipients are invalid or inaccessible."
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            notifications = NotificationService.create_bulk_notifications(
                recipients=recipients,
                title=serializer.validated_data["title"],
                message=serializer.validated_data["message"],
                notification_type=serializer.validated_data["notification_type"],
                source=Notification.Source.MANUAL,
                in_app_enabled=serializer.validated_data["in_app_enabled"],
                email_enabled=serializer.validated_data["email_enabled"],
                organization=None,
            )

        except ValueError as exc:
            return Response(
                error_payload(message=str(exc)),
                status=status.HTTP_400_BAD_REQUEST,
            )

        response_serializer = NotificationSerializer(notifications, many=True)

        return Response(
            success_payload(
                message="Notifications created successfully.",
                data=response_serializer.data,
            ),
            status=status.HTTP_201_CREATED,
        )

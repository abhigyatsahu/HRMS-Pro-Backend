
from rest_framework import serializers

from .models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    recipient_uuid = serializers.UUIDField(
        source="recipient.uuid",
        read_only=True,
    )
    recipient_email = serializers.EmailField(
        source="recipient.email",
        read_only=True,
    )
    organization_uuid = serializers.UUIDField(
        source="organization.uuid",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = Notification
        fields = [
            "uuid",
            "recipient",
            "recipient_uuid",
            "recipient_email",
            "organization",
            "organization_uuid",
            "title",
            "message",
            "notification_type",
            "source",
            "in_app_enabled",
            "email_enabled",
            "is_read",
            "read_at",
            "email_status",
            "email_sent_at",
            "created_at",
        ]

        read_only_fields = fields


class NotificationCreateSerializer(serializers.Serializer):
    recipient_uuids = serializers.ListField(
        child=serializers.UUIDField(),
        allow_empty=False,
    )

    title = serializers.CharField(max_length=255)

    message = serializers.CharField()

    notification_type = serializers.ChoiceField(
        choices=Notification.NotificationType.choices,
        default=Notification.NotificationType.GENERAL,
    )

    in_app_enabled = serializers.BooleanField(default=True)

    email_enabled = serializers.BooleanField(default=False)

    def validate(self, attrs):
        if not attrs["in_app_enabled"] and not attrs["email_enabled"]:
            raise serializers.ValidationError(
                "At least one notification channel must be enabled."
            )

        return attrs

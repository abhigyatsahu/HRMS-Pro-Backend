from rest_framework import serializers

from apps.auditlogs.models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    actor_uuid = serializers.UUIDField(
        source="actor.uuid", read_only=True, allow_null=True
    )
    actor_email = serializers.EmailField(
        source="actor.email", read_only=True, allow_null=True
    )
    organization_uuid = serializers.UUIDField(
        source="organization.uuid", read_only=True, allow_null=True
    )
    organization_name = serializers.CharField(
        source="organization.name", read_only=True, allow_null=True
    )

    class Meta:
        model = AuditLog
        fields = [
            "uuid",
            "organization_uuid",
            "organization_name",
            "actor_uuid",
            "actor_email",
            "action",
            "resource_type",
            "resource_uuid",
            "details",
            "ip_address",
            "created_at",
        ]
        read_only_fields = fields

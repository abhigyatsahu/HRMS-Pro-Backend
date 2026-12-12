import logging

from apps.auditlogs.models import AuditLog

logger = logging.getLogger(__name__)


def _extract_ip(request):
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


class AuditService:
    @staticmethod
    def log(
        *,
        action,
        resource_type,
        resource_uuid="",
        actor=None,
        organization=None,
        details=None,
        request=None,
    ):
        if organization is None and actor is not None:
            organization = getattr(actor, "organization", None)
        try:
            return AuditLog.objects.create(
                organization=organization,
                actor=actor if getattr(actor, "is_authenticated", True) else None,
                action=action,
                resource_type=resource_type,
                resource_uuid=str(resource_uuid) if resource_uuid else "",
                details=details or {},
                ip_address=_extract_ip(request),
            )
        except Exception:
            logger.exception("Failed to write audit log for action=%s", action)
            return None

from rest_framework.exceptions import PermissionDenied


def scope_queryset_to_organization(queryset, user, lookup="organization_id"):
    """
    Restrict a queryset to the authenticated user's organization unless
    the user is a SUPER_ADMIN. Users without an assigned organization receive
    an empty queryset.
    """
    if getattr(user, "role", None) == "SUPER_ADMIN":
        return queryset

    org_id = getattr(user, "organization_id", None)
    if not org_id:
        return queryset.none()

    return queryset.filter(**{lookup: org_id})


def enforce_organization_write_scope(user, target_organization=None):
    """
    Ensure non-SUPER_ADMIN users are associated with an organization and
    cannot target another organization in write payloads.
    `target_organization` may be an Organization instance, UUID, UUID string, or PK.
    """
    if getattr(user, "role", None) == "SUPER_ADMIN":
        return

    user_org = getattr(user, "organization", None)
    if user_org is None:
        raise PermissionDenied(
            "Your account is not associated with an organization."
        )

    if target_organization is None:
        return

    if hasattr(target_organization, "pk"):
        matches = target_organization.pk == user_org.pk
    elif isinstance(target_organization, int) and not isinstance(
        target_organization, bool
    ):
        matches = target_organization == user_org.pk
    else:
        matches = str(target_organization) == str(user_org.uuid)

    if not matches:
        raise PermissionDenied(
            "You do not have permission to access another organization's resources."
        )

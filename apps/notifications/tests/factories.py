
from django.contrib.auth import get_user_model

from apps.organization.models import Organization

User = get_user_model()


def create_organization(
    code="NOTIF-ORG",
    name="Notification Test Organization",
):
    return Organization.objects.create(
        code=code,
        name=name,
    )


def create_user(
    organization=None,
    email="notification@test.com",
    username="notification_user",
    role="EMPLOYEE",
    is_email_verified=True,
    is_active=True,
    **overrides,
):
    defaults = {
        "email": email,
        "username": username,
        "role": role,
        "organization": organization,
        "is_email_verified": is_email_verified,
        "is_active": is_active,
    }

    defaults.update(overrides)

    return User.objects.create_user(
        password="TestPassword@123",
        **defaults,
    )

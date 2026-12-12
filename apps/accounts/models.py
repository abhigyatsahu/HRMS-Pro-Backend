# apps/accounts/models.py

import uuid

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models

from apps.organization.models import Organization


class UserManager(BaseUserManager):
    """Custom manager supporting email-based login and createsuperuser."""

    def _generate_unique_username(self, email):
        base = (email.split("@")[0] if email else "user")[:120] or "user"
        candidate = base
        counter = 1
        while self.model.objects.filter(username=candidate).exists():
            candidate = f"{base}_{counter}"
            counter += 1
        return candidate

    def create_user(self, username=None, email=None, password=None, **extra_fields):
        email = self.normalize_email(email) if email else ""
        if not username:
            if not email:
                raise ValueError("Either email or username must be set.")
            username = self._generate_unique_username(email)

        extra_fields.setdefault("is_active", True)
        user = self.model(username=username, email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email=None, username=None, password=None, **extra_fields):
        if not email:
            raise ValueError("Superuser must have an email address.")

        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("role", self.model.Role.SUPER_ADMIN)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")

        return self.create_user(
            username=username,
            email=email,
            password=password,
            **extra_fields,
        )


class User(AbstractUser):

    class Role(models.TextChoices):
        SUPER_ADMIN = "SUPER_ADMIN", "Super Admin"
        ADMIN = "ADMIN", "Admin"
        HR_MANAGER = "HR_MANAGER", "HR Manager"
        MANAGER = "MANAGER", "Manager"
        EMPLOYEE = "EMPLOYEE", "Employee"

    uuid = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )

    email = models.EmailField(
        unique=True,
    )

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    is_email_verified = models.BooleanField(
        default=False,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.EMPLOYEE,
        db_index=True,
    )

    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="users",
        null=True,
        blank=True,
    )

    objects = UserManager()

    def __str__(self):
        return f"{self.username} ({self.email})"

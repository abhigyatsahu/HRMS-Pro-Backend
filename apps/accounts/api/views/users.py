import uuid as uuid_lib

from django.db.models import Q
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.auditlogs.services import AuditService
from apps.common.utils.response import error_payload, success_payload
from apps.core.pagination.pagination import StandardPagination
from ...models import User
from ..serializers.user import (
    UserCreateSerializer,
    UserListSerializer,
    UserUpdateSerializer,
)


USER_MANAGE_ROLES = {"SUPER_ADMIN", "ADMIN"}


def _parse_bool(value):
    if value is None or value == "":
        return None, None
    lowered = value.strip().lower()
    if lowered in {"true", "1", "yes"}:
        return True, None
    if lowered in {"false", "0", "no"}:
        return False, None
    return None, Response(
        error_payload(message="Invalid boolean value for is_active."),
        status=status.HTTP_400_BAD_REQUEST,
    )


class UserListCreateView(APIView):
    permission_classes = [IsAuthenticated]
    pagination_class = StandardPagination

    def _check_access(self, request):
        if request.user.role not in USER_MANAGE_ROLES:
            return Response(
                error_payload(
                    message="You do not have permission to manage users."
                ),
                status=status.HTTP_403_FORBIDDEN,
            )
        if request.user.role != "SUPER_ADMIN" and not request.user.organization_id:
            return Response(
                error_payload(
                    message="Your account is not associated with an organization."
                ),
                status=status.HTTP_403_FORBIDDEN,
            )
        return None

    @extend_schema(responses={200: UserListSerializer(many=True)})
    def get(self, request):
        err = self._check_access(request)
        if err:
            return err

        queryset = User.objects.select_related("organization").order_by(
            "username", "email"
        )
        if request.user.role != "SUPER_ADMIN":
            queryset = queryset.filter(
                organization_id=request.user.organization_id
            ).exclude(role=User.Role.SUPER_ADMIN)
        else:
            org_uuid = request.query_params.get("organization")
            if org_uuid:
                try:
                    parsed = uuid_lib.UUID(str(org_uuid))
                except ValueError:
                    return Response(
                        error_payload(message="Invalid organization UUID."),
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                queryset = queryset.filter(organization__uuid=parsed)

        role = request.query_params.get("role")
        if role:
            queryset = queryset.filter(role=role)

        is_active, bool_err = _parse_bool(request.query_params.get("is_active"))
        if bool_err:
            return bool_err
        if is_active is not None:
            queryset = queryset.filter(is_active=is_active)

        search = request.query_params.get("search")
        if search:
            term = search.strip()
            if term:
                queryset = queryset.filter(
                    Q(username__icontains=term)
                    | Q(email__icontains=term)
                    | Q(first_name__icontains=term)
                    | Q(last_name__icontains=term)
                )

        paginator = self.pagination_class()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = UserListSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)

    @extend_schema(
        request=UserCreateSerializer,
        responses={201: UserListSerializer},
    )
    def post(self, request):
        err = self._check_access(request)
        if err:
            return err

        data = request.data.copy()
        if request.user.role != "SUPER_ADMIN":
            data["organization"] = str(request.user.organization.uuid)

        serializer = UserCreateSerializer(data=data)
        if not serializer.is_valid():
            return Response(
                error_payload(
                    message="Validation failed.",
                    errors=serializer.errors,
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        if request.user.role != "SUPER_ADMIN":
            if serializer.validated_data.get("role") == User.Role.SUPER_ADMIN:
                return Response(
                    error_payload(
                        message="Only Super Admin can create Super Admin users."
                    ),
                    status=status.HTTP_403_FORBIDDEN,
                )

        user = serializer.save()
        if request.user.role != "SUPER_ADMIN":
            user.organization = request.user.organization
            user.save(update_fields=["organization"])

        return Response(
            success_payload(
                message="User created successfully.",
                data=UserListSerializer(user).data,
            ),
            status=status.HTTP_201_CREATED,
        )


class UserDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def _get_target_user(self, request, uuid):
        if request.user.role not in USER_MANAGE_ROLES:
            return None, Response(
                error_payload(
                    message="You do not have permission to manage users."
                ),
                status=status.HTTP_403_FORBIDDEN,
            )
        queryset = User.objects.select_related("organization")
        if request.user.role != "SUPER_ADMIN":
            if not request.user.organization_id:
                return None, Response(
                    error_payload(
                        message="Your account is not associated with an organization."
                    ),
                    status=status.HTTP_403_FORBIDDEN,
                )
            queryset = queryset.filter(
                organization_id=request.user.organization_id
            ).exclude(role=User.Role.SUPER_ADMIN)

        target = queryset.filter(uuid=uuid).first()
        if target is None:
            return None, Response(
                error_payload(message="User not found."),
                status=status.HTTP_404_NOT_FOUND,
            )
        return target, None

    @extend_schema(responses={200: UserListSerializer})
    def get(self, request, uuid):
        target, err = self._get_target_user(request, uuid)
        if err:
            return err
        return Response(
            success_payload(
                message="User retrieved successfully.",
                data=UserListSerializer(target).data,
            ),
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        request=UserUpdateSerializer,
        responses={200: UserListSerializer},
    )
    def put(self, request, uuid):
        return self._update(request, uuid, partial=False)

    @extend_schema(
        request=UserUpdateSerializer,
        responses={200: UserListSerializer},
    )
    def patch(self, request, uuid):
        return self._update(request, uuid, partial=True)

    def _update(self, request, uuid, partial):
        target, err = self._get_target_user(request, uuid)
        if err:
            return err

        serializer = UserUpdateSerializer(target, data=request.data, partial=partial)
        if not serializer.is_valid():
            return Response(
                error_payload(
                    message="Validation failed.",
                    errors=serializer.errors,
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        if request.user.role != "SUPER_ADMIN":
            if serializer.validated_data.get("role") == User.Role.SUPER_ADMIN:
                return Response(
                    error_payload(
                        message="Only Super Admin can assign Super Admin role."
                    ),
                    status=status.HTTP_403_FORBIDDEN,
                )
            if (
                "organization" in serializer.validated_data
                and serializer.validated_data["organization"]
                != request.user.organization
            ):
                return Response(
                    error_payload(
                        message="Cannot move user to another organization."
                    ),
                    status=status.HTTP_403_FORBIDDEN,
                )

        if target.pk == request.user.pk and serializer.validated_data.get("is_active") is False:
            return Response(
                error_payload(message="You cannot deactivate your own account."),
                status=status.HTTP_400_BAD_REQUEST,
            )

        previous_role = target.role
        previous_active = target.is_active
        user = serializer.save()
        if previous_role != user.role or previous_active != user.is_active:
            AuditService.log(
                action="USER_UPDATED",
                resource_type="User",
                resource_uuid=user.uuid,
                actor=request.user,
                organization=user.organization,
                details={
                    "previous_role": previous_role,
                    "new_role": user.role,
                    "previous_is_active": previous_active,
                    "new_is_active": user.is_active,
                },
                request=request,
            )
        return Response(
            success_payload(
                message="User updated successfully.",
                data=UserListSerializer(user).data,
            ),
            status=status.HTTP_200_OK,
        )

    @extend_schema(responses={200: UserListSerializer})
    def delete(self, request, uuid):
        target, err = self._get_target_user(request, uuid)
        if err:
            return err

        if target.pk == request.user.pk:
            return Response(
                error_payload(message="You cannot deactivate your own account."),
                status=status.HTTP_400_BAD_REQUEST,
            )

        target.is_active = False
        target.save(update_fields=["is_active"])
        return Response(
            success_payload(
                message="User deactivated successfully.",
                data=UserListSerializer(target).data,
            ),
            status=status.HTTP_200_OK,
        )

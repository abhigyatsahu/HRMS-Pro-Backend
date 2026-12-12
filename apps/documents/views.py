import os
import uuid as uuid_lib

from django.db.models import Q
from django.http import FileResponse
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.common.utils import scope_queryset_to_organization
from apps.common.utils.response import error_payload, success_payload
from apps.core.pagination.pagination import StandardPagination
from apps.documents.models import EmployeeDocument
from apps.documents.serializers import (
    EmployeeDocumentCreateSerializer,
    EmployeeDocumentSerializer,
    EmployeeDocumentUpdateSerializer,
)
from apps.documents.services import DocumentService


def _scope_document_queryset(queryset, user):
    scoped = scope_queryset_to_organization(
        queryset, user, lookup="organization_id"
    )
    role = getattr(user, "role", None)
    if role in (User.Role.SUPER_ADMIN, User.Role.ADMIN, User.Role.HR_MANAGER):
        return scoped
    if role == User.Role.MANAGER:
        return scoped.filter(
            Q(employee__user=user) | Q(employee__reporting_manager__user=user)
        )
    if role == User.Role.EMPLOYEE:
        return scoped.filter(employee__user=user)
    return scoped.none()


def _can_write_employee_document(user, employee):
    role = getattr(user, "role", None)
    if role == User.Role.SUPER_ADMIN:
        return True
    if not getattr(user, "organization_id", None) or employee.organization_id != user.organization_id:
        return False
    if role in (User.Role.ADMIN, User.Role.HR_MANAGER):
        return True
    if role in (User.Role.MANAGER, User.Role.EMPLOYEE):
        return employee.user_id == user.id
    return False


class EmployeeDocumentListCreateView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    pagination_class = StandardPagination

    @extend_schema(
        parameters=[
            OpenApiParameter(name="employee", type=str, required=False),
            OpenApiParameter(name="document_type", type=str, required=False),
            OpenApiParameter(name="search", type=str, required=False),
        ],
        responses={200: EmployeeDocumentSerializer(many=True)},
        summary="List Employee Documents",
    )
    def get(self, request):
        queryset = _scope_document_queryset(
            EmployeeDocument.objects.select_related(
                "organization", "employee", "uploaded_by"
            ).order_by("-created_at"),
            request.user,
        )

        employee_uuid = request.query_params.get("employee")
        if employee_uuid:
            try:
                parsed = uuid_lib.UUID(str(employee_uuid))
            except (ValueError, TypeError, AttributeError):
                raise ValidationError({"employee": "Invalid employee UUID."})
            queryset = queryset.filter(employee__uuid=parsed)

        doc_type = request.query_params.get("document_type")
        if doc_type:
            queryset = queryset.filter(document_type=doc_type)

        search = request.query_params.get("search")
        if search:
            queryset = queryset.filter(
                Q(title__icontains=search)
                | Q(employee__employee_code__icontains=search)
                | Q(employee__first_name__icontains=search)
                | Q(employee__last_name__icontains=search)
            )

        paginator = self.pagination_class()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = EmployeeDocumentSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)

    @extend_schema(
        request=EmployeeDocumentCreateSerializer,
        responses={201: EmployeeDocumentSerializer},
        summary="Upload Employee Document",
    )
    def post(self, request):
        serializer = EmployeeDocumentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        employee = serializer.validated_data["employee"]
        if not _can_write_employee_document(request.user, employee):
            raise PermissionDenied(
                "You do not have permission to upload documents for this employee."
            )

        document = DocumentService.upload_document(
            employee=employee,
            uploaded_by=request.user,
            document_type=serializer.validated_data["document_type"],
            title=serializer.validated_data["title"],
            file=serializer.validated_data["file"],
            notes=serializer.validated_data.get("notes", ""),
        )

        return Response(
            success_payload(
                message="Document uploaded successfully.",
                data=EmployeeDocumentSerializer(document).data,
            ),
            status=status.HTTP_201_CREATED,
        )


class EmployeeDocumentDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def _get_object(self, request, uuid):
        queryset = _scope_document_queryset(
            EmployeeDocument.objects.select_related(
                "organization", "employee", "uploaded_by"
            ),
            request.user,
        )
        return queryset.filter(uuid=uuid).first()

    @extend_schema(
        responses={200: EmployeeDocumentSerializer},
        summary="Retrieve Employee Document",
    )
    def get(self, request, uuid):
        doc = self._get_object(request, uuid)
        if not doc:
            return Response(
                error_payload(message="Document not found."),
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(
            success_payload(
                message="Document retrieved successfully.",
                data=EmployeeDocumentSerializer(doc).data,
            ),
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        request=EmployeeDocumentUpdateSerializer,
        responses={200: EmployeeDocumentSerializer},
        summary="Update Employee Document",
    )
    def patch(self, request, uuid):
        doc = self._get_object(request, uuid)
        if not doc:
            return Response(
                error_payload(message="Document not found."),
                status=status.HTTP_404_NOT_FOUND,
            )
        if not _can_write_employee_document(request.user, doc.employee):
            raise PermissionDenied(
                "You do not have permission to update this document."
            )

        serializer = EmployeeDocumentUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        doc = DocumentService.update_document(
            document=doc, validated_data=serializer.validated_data
        )
        return Response(
            success_payload(
                message="Document updated successfully.",
                data=EmployeeDocumentSerializer(doc).data,
            ),
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        responses={
            200: inline_serializer(
                name="EmployeeDocumentDeleteResponse",
                fields={
                    "success": serializers.BooleanField(default=True),
                    "message": serializers.CharField(
                        default="Document deleted successfully."
                    ),
                },
            )
        },
        summary="Delete Employee Document",
    )
    def delete(self, request, uuid):
        doc = self._get_object(request, uuid)
        if not doc:
            return Response(
                error_payload(message="Document not found."),
                status=status.HTTP_404_NOT_FOUND,
            )
        if not _can_write_employee_document(request.user, doc.employee):
            raise PermissionDenied(
                "You do not have permission to delete this document."
            )
        DocumentService.delete_document(document=doc)
        return Response(
            success_payload(message="Document deleted successfully.", data=None),
            status=status.HTTP_200_OK,
        )


class EmployeeDocumentDownloadView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={(200, "application/octet-stream"): bytes},
        summary="Download Employee Document",
    )
    def get(self, request, uuid):
        queryset = _scope_document_queryset(
            EmployeeDocument.objects.select_related("organization", "employee"),
            request.user,
        )
        doc = queryset.filter(uuid=uuid).first()
        if not doc or not doc.file:
            return Response(
                error_payload(message="Document not found."),
                status=status.HTTP_404_NOT_FOUND,
            )

        filename = os.path.basename(doc.file.name)
        return FileResponse(
            doc.file.open("rb"),
            as_attachment=True,
            filename=filename,
        )

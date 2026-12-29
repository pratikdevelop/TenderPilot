from django.contrib import admin
from django.db.models import Q

from apps.organizations.access import (
    WORKSPACE_ADMIN_ROLES,
    WORKSPACE_VIEW_ROLES,
    organizations_for_user,
    user_has_workspace_role,
)

from .models import Tender, TenderDocument, TenderRequirement


def _admin_visible_tenders(request):
    queryset = Tender.objects.all()
    if request.user.is_superuser:
        return queryset
    return queryset.filter(
        Q(organization__isnull=True)
        | Q(
            organization__in=organizations_for_user(
                request.user,
                roles=WORKSPACE_VIEW_ROLES,
            )
        )
    )


def _can_admin_tender(request, tender, roles):
    if not request.user.is_active or not request.user.is_staff:
        return False
    if tender.organization_id is None:
        return None
    return user_has_workspace_role(request.user, tender.organization, roles)


class TenderRequirementInline(admin.TabularInline):
    model = TenderRequirement
    extra = 0


class TenderDocumentInline(admin.TabularInline):
    model = TenderDocument
    extra = 0
    exclude = ("file",)


@admin.register(Tender)
class TenderAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "organization",
        "source",
        "authority",
        "submission_deadline",
        "status",
    )
    list_filter = ("source", "status")
    search_fields = ("title", "source_reference", "authority", "location")
    inlines = (TenderDocumentInline, TenderRequirementInline)
    exclude = ("organization", "uploaded_by", "archived_at")

    def get_queryset(self, request):
        return _admin_visible_tenders(request)

    def has_module_permission(self, request):
        return (
            request.user.is_active
            and request.user.is_staff
            and (
                super().has_module_permission(request)
                or organizations_for_user(
                    request.user,
                    roles=WORKSPACE_VIEW_ROLES,
                ).exists()
            )
        )

    def has_view_permission(self, request, obj=None):
        if obj is not None and obj.organization_id is not None:
            return _can_admin_tender(request, obj, WORKSPACE_VIEW_ROLES)
        return (
            super().has_view_permission(request, obj)
            or organizations_for_user(
                request.user,
                roles=WORKSPACE_VIEW_ROLES,
            ).exists()
        )

    def has_change_permission(self, request, obj=None):
        if obj is not None and obj.organization_id is not None:
            return _can_admin_tender(request, obj, WORKSPACE_ADMIN_ROLES)
        return super().has_change_permission(request, obj)

    def get_readonly_fields(self, request, obj=None):
        fields = list(super().get_readonly_fields(request, obj))
        if obj is not None and obj.organization_id is not None:
            fields.extend(("source", "source_reference"))
        return tuple(fields)

    def has_delete_permission(self, request, obj=None):
        if obj is not None and obj.organization_id is not None:
            # Private uploads must go through the file-aware POST removal flow.
            return False
        if obj is None and self.get_queryset(request).filter(
            organization__isnull=False
        ).exists():
            # Avoid bulk-deleting private tender records and orphaning their files.
            return False
        return super().has_delete_permission(request, obj)

    def formfield_for_choice_field(self, db_field, request, **kwargs):
        if db_field.name == "source":
            choices = Tender.Source.choices
            is_change_view = bool(
                request.resolver_match
                and request.resolver_match.kwargs.get("object_id")
            )
            if not is_change_view:
                choices = [
                    choice
                    for choice in choices
                    if choice[0] != Tender.Source.WORKSPACE_UPLOAD
                ]
            kwargs["choices"] = choices
        return super().formfield_for_choice_field(db_field, request, **kwargs)


@admin.register(TenderDocument)
class TenderDocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "tender", "extraction_status", "uploaded_at")
    exclude = ("file",)
    readonly_fields = (
        "sha256",
        "page_count",
        "extracted_text",
        "extraction_status",
        "uploaded_at",
        "updated_at",
    )
    fields = (
        "tender",
        "title",
        "source_url",
        "sha256",
        "page_count",
        "extracted_text",
        "extraction_status",
        "uploaded_at",
        "updated_at",
    )

    def get_queryset(self, request):
        return super().get_queryset(request).filter(
            tender__in=_admin_visible_tenders(request)
        )

    def has_module_permission(self, request):
        return (
            request.user.is_active
            and request.user.is_staff
            and (
                super().has_module_permission(request)
                or organizations_for_user(
                    request.user,
                    roles=WORKSPACE_VIEW_ROLES,
                ).exists()
            )
        )

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "tender":
            kwargs["queryset"] = _admin_visible_tenders(request)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def has_view_permission(self, request, obj=None):
        if obj is not None and obj.tender.organization_id is not None:
            return _can_admin_tender(request, obj.tender, WORKSPACE_VIEW_ROLES)
        return (
            super().has_view_permission(request, obj)
            or organizations_for_user(
                request.user,
                roles=WORKSPACE_VIEW_ROLES,
            ).exists()
        )

    def has_change_permission(self, request, obj=None):
        if obj is not None and obj.tender.organization_id is not None:
            return _can_admin_tender(request, obj.tender, WORKSPACE_ADMIN_ROLES)
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if obj is not None and obj.tender.organization_id is not None:
            return False
        if obj is None and self.get_queryset(request).filter(
            tender__organization__isnull=False
        ).exists():
            return False
        return super().has_delete_permission(request, obj)

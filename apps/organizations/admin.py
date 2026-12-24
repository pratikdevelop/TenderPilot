from django import forms
from django.contrib import admin
from django.db import models
from django.utils import timezone

from .access import WORKSPACE_ADMIN_ROLES
from .admin_mixins import WorkspaceScopedAdminMixin
from .models import (
    CompanyDocument,
    Organization,
    OrganizationInvitation,
    OrganizationMembership,
    SupabaseIdentity,
)


class CompanyDocumentInline(admin.TabularInline):
    model = CompanyDocument
    formfield_overrides = {models.FileField: {"widget": forms.FileInput}}
    extra = 0
    readonly_fields = ("is_verified", "verified_by", "verified_at")


@admin.register(Organization)
class OrganizationAdmin(WorkspaceScopedAdminMixin, admin.ModelAdmin):
    workspace_lookup = "__self__"
    add_roles = ()
    change_roles = WORKSPACE_ADMIN_ROLES
    delete_roles = ()
    readonly_fields = ("owner", "created_at", "updated_at")

    list_display = ("name", "legal_name", "gstin", "registered_state", "owner")
    search_fields = ("name", "legal_name", "gstin", "pan")
    inlines = (CompanyDocumentInline,)

    def has_add_permission(self, request):
        # Workspaces are created through the workspace flow, which assigns
        # ownership and the matching owner membership atomically.
        return False

    def has_delete_permission(self, request, obj=None):
        # Prevent accidental workspace deletion from the generic admin.
        return False


@admin.register(CompanyDocument)
class CompanyDocumentAdmin(WorkspaceScopedAdminMixin, admin.ModelAdmin):
    # Never render a raw MEDIA_URL link for private company evidence.
    formfield_overrides = {models.FileField: {"widget": forms.FileInput}}
    add_roles = WORKSPACE_ADMIN_ROLES
    change_roles = WORKSPACE_ADMIN_ROLES
    delete_roles = WORKSPACE_ADMIN_ROLES

    list_display = ("organization", "document_type", "is_verified", "expires_on")
    list_filter = ("document_type", "is_verified")
    readonly_fields = ("verified_by", "verified_at")

    def save_model(self, request, obj, form, change):
        if obj.is_verified:
            obj.verified_by = request.user
            obj.verified_at = obj.verified_at or timezone.now()
        else:
            obj.verified_by = None
            obj.verified_at = None
        super().save_model(request, obj, form, change)


@admin.register(SupabaseIdentity)
class SupabaseIdentityAdmin(admin.ModelAdmin):
    list_display = ("user", "supabase_user_id", "created_at")
    search_fields = ("user__username", "user__email", "supabase_user_id")
    readonly_fields = ("created_at",)

    def has_module_permission(self, request):
        return request.user.is_superuser and super().has_module_permission(request)

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser and super().has_view_permission(request, obj)

    def has_add_permission(self, request):
        return request.user.is_superuser and super().has_add_permission(request)

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser and super().has_delete_permission(request, obj)


@admin.register(OrganizationMembership)
class OrganizationMembershipAdmin(WorkspaceScopedAdminMixin, admin.ModelAdmin):
    list_display = ("organization", "user", "role", "joined_at")
    list_filter = ("role",)
    search_fields = ("organization__name", "user__email", "user__username")
    add_roles = ()
    change_roles = ()
    delete_roles = ()

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(OrganizationInvitation)
class OrganizationInvitationAdmin(WorkspaceScopedAdminMixin, admin.ModelAdmin):
    queryset_roles = WORKSPACE_ADMIN_ROLES
    view_roles = WORKSPACE_ADMIN_ROLES
    list_display = (
        "organization",
        "email",
        "role",
        "invited_by",
        "expires_at",
        "accepted_at",
    )
    list_filter = ("role",)
    search_fields = ("organization__name", "email")
    add_roles = ()
    change_roles = ()
    delete_roles = ()
    readonly_fields = ("token_hash", "created_at", "accepted_at", "accepted_by")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

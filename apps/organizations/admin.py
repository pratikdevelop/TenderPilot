from django.contrib import admin

from .models import (
    CompanyDocument,
    Organization,
    OrganizationInvitation,
    OrganizationMembership,
    SupabaseIdentity,
)


class CompanyDocumentInline(admin.TabularInline):
    model = CompanyDocument
    extra = 0


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ("name", "legal_name", "gstin", "registered_state", "owner")
    search_fields = ("name", "legal_name", "gstin", "pan")
    inlines = (CompanyDocumentInline,)


@admin.register(CompanyDocument)
class CompanyDocumentAdmin(admin.ModelAdmin):
    list_display = ("organization", "document_type", "is_verified", "expires_on")
    list_filter = ("document_type", "is_verified")


@admin.register(SupabaseIdentity)
class SupabaseIdentityAdmin(admin.ModelAdmin):
    list_display = ("user", "supabase_user_id", "created_at")
    search_fields = ("user__username", "user__email", "supabase_user_id")
    readonly_fields = ("created_at",)


@admin.register(OrganizationMembership)
class OrganizationMembershipAdmin(admin.ModelAdmin):
    list_display = ("organization", "user", "role", "joined_at")
    list_filter = ("role",)
    search_fields = ("organization__name", "user__email", "user__username")


@admin.register(OrganizationInvitation)
class OrganizationInvitationAdmin(admin.ModelAdmin):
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
    readonly_fields = ("token_hash", "created_at", "accepted_at", "accepted_by")

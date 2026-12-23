from django.contrib import admin
from django.utils import timezone

from apps.bids.models import Bid
from apps.organizations.access import (
    BID_WRITE_ROLES,
    WORKSPACE_ADMIN_ROLES,
    organizations_for_user,
    user_has_workspace_role,
)
from apps.organizations.admin_mixins import WorkspaceScopedAdminMixin
from apps.organizations.models import CompanyDocument

from .models import ComplianceItem


@admin.register(ComplianceItem)
class ComplianceItemAdmin(WorkspaceScopedAdminMixin, admin.ModelAdmin):
    workspace_lookup = "bid__organization"
    organization_fk_name = None
    add_roles = BID_WRITE_ROLES
    change_roles = BID_WRITE_ROLES
    delete_roles = WORKSPACE_ADMIN_ROLES

    list_display = ("bid", "requirement", "status", "human_verified", "updated_at")
    list_filter = ("status", "human_verified")
    readonly_fields = ("verified_by", "verified_at")

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        editable_organizations = organizations_for_user(
            request.user, BID_WRITE_ROLES
        )
        if db_field.name == "bid":
            kwargs["queryset"] = Bid.objects.filter(
                organization__in=editable_organizations
            ).select_related("organization", "tender")
        elif db_field.name == "evidence_document":
            kwargs["queryset"] = CompanyDocument.objects.filter(
                organization__in=editable_organizations
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def get_readonly_fields(self, request, obj=None):
        fields = list(super().get_readonly_fields(request, obj))
        if obj is None or not user_has_workspace_role(
            request.user, obj.bid.organization, WORKSPACE_ADMIN_ROLES
        ):
            fields.append("human_verified")
        return tuple(fields)

    def save_model(self, request, obj, form, change):
        can_verify = user_has_workspace_role(
            request.user, obj.bid.organization, WORKSPACE_ADMIN_ROLES
        )
        if can_verify and obj.human_verified:
            obj.verified_by = request.user
            obj.verified_at = timezone.now()
        else:
            # Members can update a checklist, but cannot approve it in Django admin.
            obj.human_verified = False
            obj.verified_by = None
            obj.verified_at = None
        super().save_model(request, obj, form, change)

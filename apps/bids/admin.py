from django.contrib import admin

from apps.organizations.access import BID_WRITE_ROLES, WORKSPACE_ADMIN_ROLES
from apps.organizations.admin_mixins import WorkspaceScopedAdminMixin

from .models import Bid


@admin.register(Bid)
class BidAdmin(WorkspaceScopedAdminMixin, admin.ModelAdmin):
    workspace_lookup = "organization"
    add_roles = BID_WRITE_ROLES
    change_roles = BID_WRITE_ROLES
    delete_roles = WORKSPACE_ADMIN_ROLES

    list_display = ("organization", "tender", "decision", "status", "updated_at")
    list_filter = ("decision", "status")
    search_fields = ("organization__name", "tender__title", "internal_reference")
    readonly_fields = ("created_by", "created_at", "updated_at")

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

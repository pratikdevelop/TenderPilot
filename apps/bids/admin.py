from django.contrib import admin

from apps.organizations.access import BID_WRITE_ROLES, WORKSPACE_ADMIN_ROLES
from apps.organizations.admin_mixins import WorkspaceScopedAdminMixin

from .models import Bid, BidActivity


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
        previous = None
        if change:
            previous = Bid.objects.filter(pk=obj.pk).values(
                "decision", "status", "internal_reference", "bid_amount", "decision_notes"
            ).first()
        else:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

        if previous is None:
            event_type = BidActivity.EventType.BID_CREATED
            summary = "Created the bid workspace in Django admin."
            details = {"tender_id": obj.tender_id}
        else:
            current = {
                "decision": obj.decision,
                "status": obj.status,
                "internal_reference": obj.internal_reference,
                "bid_amount": obj.bid_amount,
                "decision_notes": obj.decision_notes,
            }
            changed = [key for key, value in current.items() if previous[key] != value]
            if not changed:
                return
            event_type = BidActivity.EventType.BID_UPDATED
            labels = {
                "decision": "bid decision",
                "status": "pipeline stage",
                "internal_reference": "internal reference",
                "bid_amount": "proposed amount",
                "decision_notes": "internal notes",
            }
            summary = "Updated bid " + ", ".join(labels[key] for key in changed) + " in Django admin."
            details = {"changed_fields": changed}

        BidActivity.objects.create(
            bid=obj, actor=request.user, event_type=event_type,
            summary=summary, details=details,
        )


@admin.register(BidActivity)
class BidActivityAdmin(WorkspaceScopedAdminMixin, admin.ModelAdmin):
    workspace_lookup = "bid__organization"
    add_roles = ()
    change_roles = ()
    delete_roles = ()
    list_display = ("created_at", "bid", "actor", "event_type", "summary")
    list_filter = ("event_type", "created_at")
    search_fields = ("bid__tender__title", "summary", "actor__email")
    readonly_fields = tuple(field.name for field in BidActivity._meta.fields)
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

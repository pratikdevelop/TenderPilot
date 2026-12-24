from django.contrib import admin
from django.utils import timezone

from apps.bids.models import Bid, BidActivity
from apps.organizations.access import (
    BID_WRITE_ROLES,
    WORKSPACE_ADMIN_ROLES,
    organizations_for_user,
    user_has_workspace_role,
)
from apps.organizations.admin_mixins import WorkspaceScopedAdminMixin
from apps.organizations.models import CompanyDocument
from apps.tenders.models import WorkspaceTenderRequirement

from .models import ComplianceItem


@admin.register(ComplianceItem)
class ComplianceItemAdmin(WorkspaceScopedAdminMixin, admin.ModelAdmin):
    workspace_lookup = "bid__organization"
    organization_fk_name = None
    add_roles = BID_WRITE_ROLES
    change_roles = BID_WRITE_ROLES
    delete_roles = WORKSPACE_ADMIN_ROLES

    list_display = ("bid", "requirement_label", "status", "human_verified", "updated_at")

    @admin.display(description="Requirement")
    def requirement_label(self, obj):
        requirement = obj.requirement_details
        return requirement.description[:100] if requirement else "Requirement unavailable"
    list_filter = ("status", "human_verified")
    readonly_fields = ("verified_by", "verified_at", "assigned_to", "assigned_by", "assigned_at")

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
        elif db_field.name == "workspace_requirement":
            queryset = WorkspaceTenderRequirement.objects.filter(
                analysis__organization__in=editable_organizations
            ).select_related("analysis", "analysis__organization", "analysis__tender")
            selected_bid_id = request.POST.get("bid") or request.GET.get("bid")
            if selected_bid_id:
                selected_bid = Bid.objects.filter(
                    pk=selected_bid_id,
                    organization__in=editable_organizations,
                ).select_related("organization", "tender").first()
                if selected_bid:
                    queryset = queryset.filter(
                        analysis__organization=selected_bid.organization,
                        analysis__tender=selected_bid.tender,
                    )
                else:
                    queryset = queryset.none()
            kwargs["queryset"] = queryset
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def get_readonly_fields(self, request, obj=None):
        fields = list(super().get_readonly_fields(request, obj))
        if obj is None or not user_has_workspace_role(
            request.user, obj.bid.organization, WORKSPACE_ADMIN_ROLES
        ):
            fields.append("human_verified")
        return tuple(fields)

    def save_model(self, request, obj, form, change):
        previous = None
        if change:
            previous = ComplianceItem.objects.filter(pk=obj.pk).values(
                "status", "evidence_document_id", "human_verified"
            ).first()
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

        current = {
            "status": obj.status,
            "evidence_document_id": obj.evidence_document_id,
            "human_verified": obj.human_verified,
        }
        if previous is None or any(previous[key] != value for key, value in current.items()):
            if previous and previous["human_verified"] != current["human_verified"]:
                event_type = (
                    BidActivity.EventType.COMPLIANCE_VERIFIED
                    if current["human_verified"]
                    else BidActivity.EventType.COMPLIANCE_REOPENED
                )
                summary = "Human verification updated in Django admin for a compliance requirement."
            else:
                event_type = BidActivity.EventType.COMPLIANCE_UPDATED
                summary = "Compliance requirement updated in Django admin."
            BidActivity.objects.create(
                bid=obj.bid,
                actor=request.user,
                event_type=event_type,
                summary=summary,
                details={
                    "compliance_item_id": obj.pk,
                    "requirement_id": obj.requirement_id,
                    "workspace_requirement_id": obj.workspace_requirement_id,
                },
            )

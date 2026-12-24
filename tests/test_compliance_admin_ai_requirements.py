from django.contrib import admin
from django.test import RequestFactory

from apps.compliance.models import ComplianceItem
from apps.organizations.models import Organization, OrganizationMembership
from apps.tenders.models import Tender, TenderWorkspaceAnalysis, WorkspaceTenderRequirement
from tests.test_ai_checklist_import import make_user, make_workspace, make_tender, make_analysis


def test_compliance_admin_workspace_requirement_selector_is_scoped_to_writable_workspaces(db):
    owner_a = make_user("admin-scope-owner-a", "admin-scope-owner-a@example.com")
    owner_b = make_user("admin-scope-owner-b", "admin-scope-owner-b@example.com")
    member = make_user("admin-scope-member", "admin-scope-member@example.com")
    workspace_a = make_workspace(owner_a, "Admin workspace A")
    workspace_b = make_workspace(owner_b, "Admin workspace B")
    OrganizationMembership.objects.create(
        organization=workspace_a, user=member, role=OrganizationMembership.Role.MEMBER
    )
    tender = make_tender("ADMIN-AI-SCOPE")
    analysis_a = make_analysis(tender, workspace_a, owner_a)
    analysis_b = make_analysis(tender, workspace_b, owner_b)
    requirement_a = WorkspaceTenderRequirement.objects.create(
        analysis=analysis_a, source_fingerprint=analysis_a.source_fingerprint,
        source_index=0, description="Workspace A AI requirement",
    )
    requirement_b = WorkspaceTenderRequirement.objects.create(
        analysis=analysis_b, source_fingerprint=analysis_b.source_fingerprint,
        source_index=0, description="Workspace B AI requirement",
    )

    request = RequestFactory().get("/admin/compliance/complianceitem/add/")
    request.user = member
    model_admin = admin.site._registry[ComplianceItem]
    field = ComplianceItem._meta.get_field("workspace_requirement")
    form_field = model_admin.formfield_for_foreignkey(field, request)

    assert list(form_field.queryset.values_list("pk", flat=True)) == [requirement_a.pk]
    assert requirement_b.pk not in form_field.queryset.values_list("pk", flat=True)


def test_compliance_admin_selector_narrows_to_selected_bid_tender_and_workspace(db):
    owner = make_user("admin-narrow-owner", "admin-narrow-owner@example.com")
    workspace = make_workspace(owner, "Admin narrow workspace")
    tender_a = make_tender("ADMIN-NARROW-A")
    tender_b = make_tender("ADMIN-NARROW-B")
    analysis_a = make_analysis(tender_a, workspace, owner)
    analysis_b = make_analysis(tender_b, workspace, owner)
    requirement_a = WorkspaceTenderRequirement.objects.create(
        analysis=analysis_a, source_fingerprint=analysis_a.source_fingerprint,
        source_index=0, description="Tender A AI requirement",
    )
    requirement_b = WorkspaceTenderRequirement.objects.create(
        analysis=analysis_b, source_fingerprint=analysis_b.source_fingerprint,
        source_index=0, description="Tender B AI requirement",
    )
    from apps.bids.models import Bid
    bid = Bid.objects.create(organization=workspace, tender=tender_a, created_by=owner)

    request = RequestFactory().get(
        "/admin/compliance/complianceitem/add/", {"bid": str(bid.pk)}
    )
    request.user = owner
    model_admin = admin.site._registry[ComplianceItem]
    field = ComplianceItem._meta.get_field("workspace_requirement")
    form_field = model_admin.formfield_for_foreignkey(field, request)

    assert list(form_field.queryset.values_list("pk", flat=True)) == [requirement_a.pk]
    assert requirement_b.pk not in form_field.queryset.values_list("pk", flat=True)

import pytest
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ValidationError
from django.test import RequestFactory

from apps.bids.admin import BidAdmin
from apps.bids.models import Bid
from apps.compliance.admin import ComplianceItemAdmin
from apps.compliance.models import ComplianceItem
from apps.organizations.access import (
    BID_WRITE_ROLES,
    WORKSPACE_VIEW_ROLES,
    filter_by_user_workspaces,
    organizations_for_user,
    user_has_workspace_role,
)
from apps.organizations.admin import CompanyDocumentAdmin
from apps.organizations.models import (
    CompanyDocument,
    Organization,
    OrganizationMembership,
)
from apps.tenders.models import Tender, TenderRequirement


def make_user(username, email):
    return get_user_model().objects.create_user(
        username=username,
        email=email,
        password="test-password-123",
    )


def make_organization(name, owner):
    organization = Organization.objects.create(name=name, owner=owner)
    OrganizationMembership.objects.create(
        organization=organization,
        user=owner,
        role=OrganizationMembership.Role.OWNER,
    )
    return organization


def make_tender(reference, title):
    return Tender.objects.create(
        source=Tender.Source.CPPP,
        source_reference=reference,
        title=title,
        source_url=f"https://example.com/tender/{reference}",
    )


@pytest.mark.django_db
def test_workspace_query_helpers_apply_membership_and_role_filters():
    owner = make_user("org-owner", "owner@example.com")
    member = make_user("workspace-member", "member@example.com")
    viewer = make_user("workspace-viewer", "viewer@example.com")
    organization = make_organization("Workspace A", owner)
    OrganizationMembership.objects.create(
        organization=organization,
        user=member,
        role=OrganizationMembership.Role.MEMBER,
        invited_by=owner,
    )
    OrganizationMembership.objects.create(
        organization=organization,
        user=viewer,
        role=OrganizationMembership.Role.VIEWER,
        invited_by=owner,
    )

    other_owner = make_user("other-owner", "other@example.com")
    other_organization = make_organization("Workspace B", other_owner)

    assert list(organizations_for_user(member)) == [organization]
    assert list(organizations_for_user(member, BID_WRITE_ROLES)) == [organization]
    assert list(organizations_for_user(viewer, WORKSPACE_VIEW_ROLES)) == [organization]
    assert not organizations_for_user(viewer, BID_WRITE_ROLES).exists()
    assert not organizations_for_user(member).filter(pk=other_organization.pk).exists()
    assert user_has_workspace_role(member, organization, BID_WRITE_ROLES)
    assert user_has_workspace_role(viewer, organization, WORKSPACE_VIEW_ROLES)
    assert not user_has_workspace_role(viewer, organization, BID_WRITE_ROLES)
    assert not user_has_workspace_role(member, None, WORKSPACE_VIEW_ROLES)
    assert not organizations_for_user(AnonymousUser()).exists()


@pytest.mark.django_db
def test_admin_querysets_and_permissions_are_workspace_scoped():
    owner_a = make_user("owner-a", "owner-a@example.com")
    owner_b = make_user("owner-b", "owner-b@example.com")
    member = make_user("member-a", "member-a@example.com")
    viewer = make_user("viewer-a", "viewer-a@example.com")
    outsider = make_user("outsider", "outsider@example.com")
    organization_a = make_organization("Workspace A", owner_a)
    organization_b = make_organization("Workspace B", owner_b)
    OrganizationMembership.objects.create(
        organization=organization_a,
        user=member,
        role=OrganizationMembership.Role.MEMBER,
        invited_by=owner_a,
    )
    OrganizationMembership.objects.create(
        organization=organization_a,
        user=viewer,
        role=OrganizationMembership.Role.VIEWER,
        invited_by=owner_a,
    )

    tender_a = make_tender("TENDER-A", "Public tender A")
    tender_b = make_tender("TENDER-B", "Public tender B")
    bid_a = Bid.objects.create(
        organization=organization_a,
        tender=tender_a,
        created_by=member,
    )
    bid_b = Bid.objects.create(
        organization=organization_b,
        tender=tender_b,
        created_by=owner_b,
    )
    document_a = CompanyDocument.objects.create(
        organization=organization_a,
        document_type=CompanyDocument.DocumentType.OTHER,
        original_filename="workspace-a.pdf",
    )
    document_b = CompanyDocument.objects.create(
        organization=organization_b,
        document_type=CompanyDocument.DocumentType.OTHER,
        original_filename="workspace-b.pdf",
    )
    requirement_a = TenderRequirement.objects.create(
        tender=tender_a,
        description="Eligibility requirement A",
    )
    requirement_b = TenderRequirement.objects.create(
        tender=tender_b,
        description="Eligibility requirement B",
    )
    compliance_a = ComplianceItem.objects.create(
        bid=bid_a,
        requirement=requirement_a,
        evidence_document=document_a,
    )
    compliance_b = ComplianceItem.objects.create(
        bid=bid_b,
        requirement=requirement_b,
        evidence_document=document_b,
    )

    bid_admin = BidAdmin(Bid, admin.site)
    compliance_admin = ComplianceItemAdmin(ComplianceItem, admin.site)
    document_admin = CompanyDocumentAdmin(CompanyDocument, admin.site)

    request = RequestFactory().get("/admin/")
    for user in (member, viewer, outsider):
        user.is_staff = True

    request.user = member
    assert list(bid_admin.get_queryset(request)) == [bid_a]
    assert list(compliance_admin.get_queryset(request)) == [compliance_a]
    assert list(document_admin.get_queryset(request)) == [document_a]
    assert bid_admin.has_view_permission(request, bid_a)
    assert bid_admin.has_change_permission(request, bid_a)
    assert not bid_admin.has_delete_permission(request, bid_a)
    assert not bid_admin.has_view_permission(request, bid_b)

    request.user = viewer
    assert bid_admin.has_view_permission(request, bid_a)
    assert not bid_admin.has_change_permission(request, bid_a)
    assert not bid_admin.has_delete_permission(request, bid_a)

    request.user = outsider
    assert not bid_admin.get_queryset(request).exists()
    assert not bid_admin.has_view_permission(request, bid_a)
    assert not document_admin.get_queryset(request).filter(pk=document_a.pk).exists()

    request.user = member
    assert compliance_b.pk not in set(
        compliance_admin.get_queryset(request).values_list("pk", flat=True)
    )
    assert document_b.pk not in set(
        document_admin.get_queryset(request).values_list("pk", flat=True)
    )

    scoped_bids = filter_by_user_workspaces(
        Bid.objects.all(), member, "organization"
    )
    assert set(scoped_bids.values_list("pk", flat=True)) == {bid_a.pk}
    assert bid_b.pk not in set(scoped_bids.values_list("pk", flat=True))


@pytest.mark.django_db
def test_bid_admin_organization_choices_only_include_writable_workspaces():
    owner = make_user("org-owner", "owner@example.com")
    member = make_user("workspace-member", "member@example.com")
    other_owner = make_user("other-owner", "other@example.com")
    organization = make_organization("Workspace A", owner)
    other_organization = make_organization("Workspace B", other_owner)
    OrganizationMembership.objects.create(
        organization=organization,
        user=member,
        role=OrganizationMembership.Role.MEMBER,
        invited_by=owner,
    )

    request = RequestFactory().get("/admin/")
    request.user = member
    member.is_staff = True
    bid_admin = BidAdmin(Bid, admin.site)
    field = bid_admin.formfield_for_foreignkey(
        Bid._meta.get_field("organization"), request
    )

    assert set(field.queryset.values_list("pk", flat=True)) == {organization.pk}
    assert other_organization.pk not in set(field.queryset.values_list("pk", flat=True))


@pytest.mark.django_db
def test_compliance_item_validation_rejects_cross_tender_and_cross_workspace_references():
    owner_a = make_user("owner-a", "owner-a@example.com")
    owner_b = make_user("owner-b", "owner-b@example.com")
    organization_a = make_organization("Workspace A", owner_a)
    organization_b = make_organization("Workspace B", owner_b)
    tender_a = make_tender("TENDER-A", "Public tender A")
    tender_b = make_tender("TENDER-B", "Public tender B")
    bid = Bid.objects.create(
        organization=organization_a,
        tender=tender_a,
        created_by=owner_a,
    )
    wrong_requirement = TenderRequirement.objects.create(
        tender=tender_b,
        description="Requirement from another tender",
    )
    wrong_document = CompanyDocument.objects.create(
        organization=organization_b,
        document_type=CompanyDocument.DocumentType.OTHER,
    )
    item = ComplianceItem(
        bid=bid,
        requirement=wrong_requirement,
        evidence_document=wrong_document,
    )

    with pytest.raises(ValidationError) as exc:
        item.full_clean()
    assert "requirement" in exc.value.message_dict
    assert "evidence_document" in exc.value.message_dict



@pytest.mark.django_db
def test_compliance_admin_members_cannot_mark_items_human_verified():
    owner = make_user("compliance-admin-owner", "compliance-admin-owner@example.com")
    member = make_user("compliance-admin-member", "compliance-admin-member@example.com")
    organization = make_organization("Compliance admin workspace", owner)
    OrganizationMembership.objects.create(
        organization=organization,
        user=member,
        role=OrganizationMembership.Role.MEMBER,
        invited_by=owner,
    )
    tender = make_tender("COMPLIANCE-ADMIN", "Compliance admin tender")
    bid = Bid.objects.create(
        organization=organization,
        tender=tender,
        created_by=owner,
    )
    requirement = TenderRequirement.objects.create(
        tender=tender,
        description="A reviewed compliance clause",
    )
    item = ComplianceItem.objects.create(
        bid=bid,
        requirement=requirement,
        status=ComplianceItem.Status.SATISFIED,
    )
    compliance_admin = ComplianceItemAdmin(ComplianceItem, admin.site)

    request = RequestFactory().post("/admin/")
    request.user = member
    member.is_staff = True
    assert compliance_admin.has_change_permission(request, item)
    assert "human_verified" in compliance_admin.get_readonly_fields(request, item)

    item.human_verified = True
    compliance_admin.save_model(request, item, form=None, change=True)
    item.refresh_from_db()
    assert item.human_verified is False
    assert item.verified_by is None
    assert item.verified_at is None

    request.user = owner
    owner.is_staff = True
    assert "human_verified" not in compliance_admin.get_readonly_fields(request, item)
    item.human_verified = True
    compliance_admin.save_model(request, item, form=None, change=True)
    item.refresh_from_db()
    assert item.human_verified is True
    assert item.verified_by_id == owner.pk
    assert item.verified_at is not None

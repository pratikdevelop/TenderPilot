from datetime import timedelta

import pytest
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import RequestFactory
from django.urls import reverse
from django.utils import timezone

from apps.bids.admin import BidActivityAdmin
from apps.bids.models import Bid, BidActivity
from apps.compliance.models import ComplianceItem
from apps.organizations.models import Organization, OrganizationMembership
from apps.tenders.models import Tender, TenderRequirement


def make_user(username, email):
    return get_user_model().objects.create_user(
        username=username, email=email, password="testing-password-123"
    )


def make_workspace(owner, name="Review workspace"):
    workspace = Organization.objects.create(name=name, owner=owner)
    OrganizationMembership.objects.create(
        organization=workspace, user=owner, role=OrganizationMembership.Role.OWNER
    )
    return workspace


def add_member(workspace, user, role=OrganizationMembership.Role.MEMBER):
    OrganizationMembership.objects.create(
        organization=workspace, user=user, role=role, invited_by=workspace.owner
    )


def make_bid(workspace, creator, reference="ACTIVITY-001"):
    tender = Tender.objects.create(
        source=Tender.Source.CPPP,
        source_reference=reference,
        title=f"Industrial procurement {reference}",
        source_url=f"https://example.com/tenders/{reference}",
        submission_deadline=timezone.now() + timedelta(days=10),
    )
    requirement = TenderRequirement.objects.create(
        tender=tender,
        category=TenderRequirement.Category.ELIGIBILITY,
        clause_reference="2.4",
        description="The bidder must maintain a valid registration.",
    )
    bid = Bid.objects.create(organization=workspace, tender=tender, created_by=creator)
    return bid, requirement


@pytest.mark.django_db
def test_owner_can_assign_reviewer_and_only_assignee_or_admin_can_update(client):
    owner = make_user("review-owner", "review-owner@example.com")
    reviewer = make_user("reviewer-one", "reviewer-one@example.com")
    other_member = make_user("reviewer-two", "reviewer-two@example.com")
    viewer = make_user("review-viewer", "review-viewer@example.com")
    workspace = make_workspace(owner)
    add_member(workspace, reviewer)
    add_member(workspace, other_member)
    add_member(workspace, viewer, OrganizationMembership.Role.VIEWER)
    bid, requirement = make_bid(workspace, owner)
    item = ComplianceItem.objects.create(bid=bid, requirement=requirement)
    detail_url = reverse("workspace_bid_detail", args=(workspace.pk, bid.pk))
    assign_url = reverse("workspace_assign_compliance_reviewer", args=(workspace.pk, bid.pk, item.pk))

    client.force_login(owner)
    response = client.post(assign_url, {"assigned_to": reviewer.pk})
    assert response.status_code == 302
    item.refresh_from_db()
    assert item.assigned_to_id == reviewer.pk
    assert item.assigned_by_id == owner.pk
    assert item.assigned_at is not None
    assert BidActivity.objects.filter(
        bid=bid, event_type=BidActivity.EventType.REVIEWER_ASSIGNED, actor=owner
    ).exists()

    client.force_login(other_member)
    denied = client.post(detail_url, {
        "form_kind": "compliance",
        "compliance_item_id": item.pk,
        "status": ComplianceItem.Status.IN_PROGRESS,
        "evidence_document": "",
    })
    assert denied.status_code == 403

    client.force_login(reviewer)
    allowed = client.post(detail_url, {
        "form_kind": "compliance",
        "compliance_item_id": item.pk,
        "status": ComplianceItem.Status.IN_PROGRESS,
        "evidence_document": "",
    })
    assert allowed.status_code == 302
    item.refresh_from_db()
    assert item.status == ComplianceItem.Status.IN_PROGRESS

    client.force_login(viewer)
    assert client.post(assign_url, {"assigned_to": reviewer.pk}).status_code == 403
    assert client.post(detail_url, {
        "form_kind": "compliance",
        "compliance_item_id": item.pk,
        "status": ComplianceItem.Status.SATISFIED,
        "evidence_document": "",
    }).status_code == 403


@pytest.mark.django_db
def test_reviewer_picker_rejects_viewers_and_other_workspaces(client):
    owner = make_user("assign-owner", "assign-owner@example.com")
    member = make_user("assign-member", "assign-member@example.com")
    viewer = make_user("assign-viewer", "assign-viewer@example.com")
    other_owner = make_user("assign-other-owner", "assign-other-owner@example.com")
    workspace = make_workspace(owner, "Workspace A")
    make_workspace(other_owner, "Workspace B")
    add_member(workspace, member)
    add_member(workspace, viewer, OrganizationMembership.Role.VIEWER)
    bid, requirement = make_bid(workspace, owner, "ACTIVITY-002")
    item = ComplianceItem.objects.create(bid=bid, requirement=requirement)
    assign_url = reverse("workspace_assign_compliance_reviewer", args=(workspace.pk, bid.pk, item.pk))

    client.force_login(owner)
    assert client.post(assign_url, {"assigned_to": viewer.pk}).status_code == 400
    assert client.post(assign_url, {"assigned_to": other_owner.pk}).status_code == 400
    item.refresh_from_db()
    assert item.assigned_to is None
    assert not BidActivity.objects.filter(
        bid=bid, event_type=BidActivity.EventType.REVIEWER_ASSIGNED
    ).exists()

    invalid_item = ComplianceItem(bid=bid, requirement=requirement, assigned_to=viewer)
    with pytest.raises(ValidationError) as exc:
        invalid_item.full_clean()
    assert "assigned_to" in exc.value.message_dict


@pytest.mark.django_db
def test_assignment_can_be_reassigned_and_unassigned_with_audit_events(client):
    owner = make_user("reassign-owner", "reassign-owner@example.com")
    reviewer_a = make_user("reassign-a", "reassign-a@example.com")
    reviewer_b = make_user("reassign-b", "reassign-b@example.com")
    workspace = make_workspace(owner, "Reassignment workspace")
    add_member(workspace, reviewer_a)
    add_member(workspace, reviewer_b)
    bid, requirement = make_bid(workspace, owner, "ACTIVITY-003")
    item = ComplianceItem.objects.create(bid=bid, requirement=requirement)
    url = reverse("workspace_assign_compliance_reviewer", args=(workspace.pk, bid.pk, item.pk))

    client.force_login(owner)
    assert client.post(url, {"assigned_to": reviewer_a.pk}).status_code == 302
    assert client.post(url, {"assigned_to": reviewer_b.pk}).status_code == 302
    item.refresh_from_db()
    assert item.assigned_to_id == reviewer_b.pk
    assert item.assigned_by_id == owner.pk
    assert BidActivity.objects.filter(
        bid=bid, event_type=BidActivity.EventType.REVIEWER_ASSIGNED
    ).count() == 2

    assert client.post(url, {"assigned_to": ""}).status_code == 302
    item.refresh_from_db()
    assert item.assigned_to is None
    assert item.assigned_by is None
    assert item.assigned_at is None
    assert BidActivity.objects.filter(
        bid=bid, event_type=BidActivity.EventType.REVIEWER_UNASSIGNED
    ).count() == 1


@pytest.mark.django_db
def test_bid_activity_timeline_records_creation_updates_assignment_and_verification(client):
    owner = make_user("timeline-owner", "timeline-owner@example.com")
    reviewer = make_user("timeline-reviewer", "timeline-reviewer@example.com")
    workspace = make_workspace(owner, "Timeline workspace")
    add_member(workspace, reviewer)
    tender = Tender.objects.create(
        source=Tender.Source.CPPP,
        source_reference="TIMELINE-001",
        title="Timeline procurement",
        source_url="https://example.com/tenders/TIMELINE-001",
        submission_deadline=timezone.now() + timedelta(days=20),
    )
    requirement = TenderRequirement.objects.create(
        tender=tender,
        clause_reference="4.2",
        description="The supplier must provide an audited certificate.",
    )

    client.force_login(owner)
    start_url = reverse("workspace_start_bid", args=(workspace.pk, tender.pk))
    assert client.post(start_url).status_code == 302
    bid = Bid.objects.get(organization=workspace, tender=tender)
    item = ComplianceItem.objects.get(bid=bid, requirement=requirement)
    assert BidActivity.objects.filter(bid=bid, event_type=BidActivity.EventType.BID_CREATED).exists()
    assert BidActivity.objects.filter(bid=bid, event_type=BidActivity.EventType.CHECKLIST_CREATED).exists()

    detail_url = reverse("workspace_bid_detail", args=(workspace.pk, bid.pk))
    client.post(detail_url, {
        "form_kind": "bid",
        "decision": Bid.Decision.BID,
        "status": Bid.Status.IN_PROGRESS,
        "internal_reference": "TP-REVIEW-01",
        "bid_amount": "125000.00",
        "decision_notes": "Sensitive commercial notes should not be copied into the audit log.",
    })
    bid_update = BidActivity.objects.get(bid=bid, event_type=BidActivity.EventType.BID_UPDATED)
    assert "internal notes" in bid_update.summary
    assert "Sensitive commercial notes" not in str(bid_update.details)

    assign_url = reverse("workspace_assign_compliance_reviewer", args=(workspace.pk, bid.pk, item.pk))
    client.post(assign_url, {"assigned_to": reviewer.pk})
    client.force_login(reviewer)
    client.post(detail_url, {
        "form_kind": "compliance",
        "compliance_item_id": item.pk,
        "status": ComplianceItem.Status.SATISFIED,
        "evidence_document": "",
    })
    client.force_login(owner)
    verify_url = reverse("workspace_verify_compliance_item", args=(workspace.pk, bid.pk, item.pk))
    client.post(verify_url)

    event_types = set(BidActivity.objects.filter(bid=bid).values_list("event_type", flat=True))
    assert {
        BidActivity.EventType.BID_CREATED,
        BidActivity.EventType.CHECKLIST_CREATED,
        BidActivity.EventType.BID_UPDATED,
        BidActivity.EventType.REVIEWER_ASSIGNED,
        BidActivity.EventType.COMPLIANCE_UPDATED,
        BidActivity.EventType.COMPLIANCE_VERIFIED,
    }.issubset(event_types)

    timeline = client.get(detail_url)
    assert timeline.status_code == 200
    assert b"Bid activity" in timeline.content
    assert b"Human verified" in timeline.content
    assert b"timeline-owner" in timeline.content
    assert b"timeline-reviewer" in timeline.content


@pytest.mark.django_db
def test_bid_activity_admin_is_read_only_and_workspace_scoped():
    owner_a = make_user("activity-owner-a", "activity-owner-a@example.com")
    owner_b = make_user("activity-owner-b", "activity-owner-b@example.com")
    member = make_user("activity-member", "activity-member@example.com")
    workspace_a = make_workspace(owner_a, "Activity Workspace A")
    workspace_b = make_workspace(owner_b, "Activity Workspace B")
    add_member(workspace_a, member)
    tender_a = Tender.objects.create(
        source=Tender.Source.CPPP,
        source_reference="ADMIN-ACTIVITY-A",
        title="Admin activity A",
        source_url="https://example.com/tenders/admin-a",
    )
    tender_b = Tender.objects.create(
        source=Tender.Source.CPPP,
        source_reference="ADMIN-ACTIVITY-B",
        title="Admin activity B",
        source_url="https://example.com/tenders/admin-b",
    )
    bid_a = Bid.objects.create(organization=workspace_a, tender=tender_a, created_by=owner_a)
    bid_b = Bid.objects.create(organization=workspace_b, tender=tender_b, created_by=owner_b)
    activity_a = BidActivity.objects.create(
        bid=bid_a, actor=owner_a,
        event_type=BidActivity.EventType.BID_CREATED, summary="Created A",
    )
    activity_b = BidActivity.objects.create(
        bid=bid_b, actor=owner_b,
        event_type=BidActivity.EventType.BID_CREATED, summary="Created B",
    )

    request = RequestFactory().get("/admin/")
    request.user = member
    member.is_staff = True
    activity_admin = BidActivityAdmin(BidActivity, admin.site)
    assert list(activity_admin.get_queryset(request)) == [activity_a]
    assert not activity_admin.has_add_permission(request)
    assert not activity_admin.has_change_permission(request, activity_a)
    assert not activity_admin.has_delete_permission(request, activity_a)
    assert activity_b.pk not in set(
        activity_admin.get_queryset(request).values_list("pk", flat=True)
    )

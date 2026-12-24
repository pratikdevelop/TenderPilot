from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from apps.bids.models import Bid
from apps.organizations.models import Organization, OrganizationMembership
from apps.tenders.models import Tender


def make_user(username, email):
    return get_user_model().objects.create_user(
        username=username,
        email=email,
        password="testing-password-123",
    )


def make_workspace(owner, name="Acme Supplies"):
    workspace = Organization.objects.create(name=name, owner=owner)
    OrganizationMembership.objects.create(
        organization=workspace,
        user=owner,
        role=OrganizationMembership.Role.OWNER,
    )
    return workspace


def add_member(workspace, user, role=OrganizationMembership.Role.MEMBER):
    OrganizationMembership.objects.create(
        organization=workspace,
        user=user,
        role=role,
        invited_by=workspace.owner,
    )


def make_tender(reference="TENDER-001", **kwargs):
    values = {
        "source": Tender.Source.CPPP,
        "source_reference": reference,
        "title": f"Supply of industrial safety equipment {reference}",
        "authority": "Central Procurement Authority",
        "source_url": f"https://example.com/tenders/{reference}",
        "submission_deadline": timezone.now() + timedelta(days=12),
    }
    values.update(kwargs)
    return Tender.objects.create(**values)


@pytest.mark.django_db
def test_workspace_tender_library_is_shared_but_requires_workspace_access(client):
    owner = make_user("library-owner", "owner@example.com")
    member = make_user("library-member", "member@example.com")
    outsider = make_user("library-outsider", "outsider@example.com")
    workspace = make_workspace(owner)
    add_member(workspace, member)
    tender = make_tender()

    client.force_login(member)
    response = client.get(reverse("workspace_tender_list", args=(workspace.pk,)))
    assert response.status_code == 200
    assert tender.title in response.content.decode()

    client.force_login(outsider)
    response = client.get(reverse("workspace_tender_list", args=(workspace.pk,)))
    assert response.status_code == 404


@pytest.mark.django_db
def test_workspace_member_can_start_one_bid_for_a_tender(client):
    owner = make_user("bid-owner", "owner@example.com")
    member = make_user("bid-member", "member@example.com")
    workspace = make_workspace(owner)
    add_member(workspace, member)
    tender = make_tender()

    client.force_login(member)
    url = reverse("workspace_start_bid", args=(workspace.pk, tender.pk))
    response = client.post(url)

    bid = Bid.objects.get(organization=workspace, tender=tender)
    assert response.status_code == 302
    assert response.url == reverse(
        "workspace_bid_detail", args=(workspace.pk, bid.pk)
    )
    assert bid.created_by == member
    assert bid.decision == Bid.Decision.UNDECIDED
    assert bid.status == Bid.Status.DRAFT

    client.post(url)
    assert Bid.objects.filter(organization=workspace, tender=tender).count() == 1


@pytest.mark.django_db
def test_viewer_can_browse_but_cannot_start_or_edit_a_bid(client):
    owner = make_user("viewer-owner", "owner@example.com")
    viewer = make_user("viewer-user", "viewer@example.com")
    workspace = make_workspace(owner)
    add_member(workspace, viewer, OrganizationMembership.Role.VIEWER)
    tender = make_tender("TENDER-READONLY")
    existing_tender = make_tender("TENDER-EXISTING")
    bid = Bid.objects.create(
        organization=workspace,
        tender=existing_tender,
        created_by=owner,
    )

    client.force_login(viewer)
    tender_page = client.get(
        reverse("workspace_tender_detail", args=(workspace.pk, tender.pk))
    )
    assert tender_page.status_code == 200
    assert b"Viewer access" in tender_page.content

    start_response = client.post(
        reverse("workspace_start_bid", args=(workspace.pk, tender.pk))
    )
    assert start_response.status_code == 403

    edit_response = client.post(
        reverse("workspace_bid_detail", args=(workspace.pk, bid.pk)),
        {"decision": Bid.Decision.NO_BID, "status": Bid.Status.DRAFT},
    )
    assert edit_response.status_code == 403
    bid.refresh_from_db()
    assert bid.decision == Bid.Decision.UNDECIDED


@pytest.mark.django_db
def test_bid_pipeline_only_lists_and_opens_the_selected_workspace(client):
    owner_a = make_user("pipeline-owner-a", "owner-a@example.com")
    owner_b = make_user("pipeline-owner-b", "owner-b@example.com")
    member = make_user("pipeline-member", "member@example.com")
    workspace_a = make_workspace(owner_a, "Workspace A")
    workspace_b = make_workspace(owner_b, "Workspace B")
    add_member(workspace_a, member)
    tender_a = make_tender("TENDER-A")
    tender_b = make_tender("TENDER-B")
    bid_a = Bid.objects.create(
        organization=workspace_a,
        tender=tender_a,
        created_by=member,
    )
    bid_b = Bid.objects.create(
        organization=workspace_b,
        tender=tender_b,
        created_by=owner_b,
    )

    client.force_login(member)
    pipeline = client.get(reverse("workspace_bid_list", args=(workspace_a.pk,)))
    assert pipeline.status_code == 200
    assert bid_a.tender.title.encode() in pipeline.content
    assert bid_b.tender.title.encode() not in pipeline.content

    cross_workspace = client.get(
        reverse("workspace_bid_detail", args=(workspace_a.pk, bid_b.pk))
    )
    assert cross_workspace.status_code == 404


@pytest.mark.django_db
def test_workspace_member_can_update_bid_decision_and_pipeline_stage(client):
    owner = make_user("edit-owner", "owner@example.com")
    member = make_user("edit-member", "member@example.com")
    workspace = make_workspace(owner)
    add_member(workspace, member)
    tender = make_tender()
    bid = Bid.objects.create(
        organization=workspace,
        tender=tender,
        created_by=owner,
    )

    client.force_login(member)
    response = client.post(
        reverse("workspace_bid_detail", args=(workspace.pk, bid.pk)),
        {
            "decision": Bid.Decision.BID,
            "status": Bid.Status.IN_PROGRESS,
            "internal_reference": "ACME-2026-01",
            "bid_amount": "125000.00",
            "decision_notes": "Eligibility review is complete.",
        },
    )

    assert response.status_code == 302
    bid.refresh_from_db()
    assert bid.decision == Bid.Decision.BID
    assert bid.status == Bid.Status.IN_PROGRESS
    assert bid.internal_reference == "ACME-2026-01"
    assert bid.bid_amount == 125000
    assert bid.created_by == owner


@pytest.mark.django_db
def test_closed_tender_cannot_start_a_new_bid(client):
    owner = make_user("closed-owner", "closed-owner@example.com")
    workspace = make_workspace(owner)
    tender = make_tender(
        "TENDER-CLOSED",
        status=Tender.Status.CLOSED,
        submission_deadline=timezone.now() - timedelta(days=1),
    )

    client.force_login(owner)
    response = client.post(
        reverse("workspace_start_bid", args=(workspace.pk, tender.pk))
    )

    assert response.status_code == 302
    assert not Bid.objects.filter(organization=workspace, tender=tender).exists()

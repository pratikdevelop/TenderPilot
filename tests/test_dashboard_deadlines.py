from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from apps.bids.models import Bid
from apps.organizations.models import Organization, OrganizationMembership
from apps.tenders.models import Tender


def make_user(username, email):
    return get_user_model().objects.create_user(username=username, email=email, password="testing-password-123")


def make_workspace(owner, name):
    workspace = Organization.objects.create(name=name, owner=owner)
    OrganizationMembership.objects.create(
        organization=workspace, user=owner, role=OrganizationMembership.Role.OWNER
    )
    return workspace


def make_bid(workspace, creator, ref, deadline, *, decision=Bid.Decision.BID, status=Bid.Status.IN_PROGRESS):
    tender = Tender.objects.create(
        source=Tender.Source.CPPP,
        source_reference=ref,
        title=f"Supply tender {ref}",
        source_url=f"https://example.com/{ref}",
        submission_deadline=deadline,
    )
    return Bid.objects.create(
        organization=workspace, tender=tender, created_by=creator, decision=decision, status=status
    )


@pytest.mark.django_db
def test_dashboard_deadline_queue_only_shows_active_bids_from_accessible_workspaces(client):
    owner = make_user("deadline-owner", "deadline-owner@example.com")
    member = make_user("deadline-member", "deadline-member@example.com")
    other_owner = make_user("deadline-other-owner", "deadline-other-owner@example.com")
    own_workspace = make_workspace(owner, "Own workspace")
    other_workspace = make_workspace(other_owner, "Private workspace")
    OrganizationMembership.objects.create(
        organization=own_workspace,
        user=member,
        role=OrganizationMembership.Role.MEMBER,
    )
    now = timezone.now()
    own_bid = make_bid(own_workspace, member, "OWN-DUE", now + timedelta(days=3))
    foreign_bid = make_bid(other_workspace, other_owner, "FOREIGN-DUE", now + timedelta(days=2))
    make_bid(own_workspace, member, "NO-BID-DUE", now + timedelta(days=1), decision=Bid.Decision.NO_BID)
    make_bid(own_workspace, member, "SUBMITTED-DUE", now + timedelta(days=1), status=Bid.Status.SUBMITTED)

    client.force_login(member)
    response = client.get(reverse("dashboard"))

    assert response.status_code == 200
    assert own_bid.tender.title.encode() in response.content
    assert other_workspace.name.encode() not in response.content
    foreign_bid_url = reverse(
        "workspace_bid_detail", args=(other_workspace.pk, foreign_bid.pk)
    )
    assert foreign_bid_url.encode() not in response.content
    deadline_section = response.content.split(b'id="deadline-watch"', 1)[1].split(
        b'id="recent-work"', 1
    )[0]
    own_bid_url = reverse("workspace_bid_detail", args=(own_workspace.pk, own_bid.pk))
    no_bid = Bid.objects.get(tender__source_reference="NO-BID-DUE")
    submitted = Bid.objects.get(tender__source_reference="SUBMITTED-DUE")
    no_bid_url = reverse("workspace_bid_detail", args=(own_workspace.pk, no_bid.pk))
    submitted_url = reverse("workspace_bid_detail", args=(own_workspace.pk, submitted.pk))
    assert own_bid_url.encode() in deadline_section
    assert no_bid_url.encode() not in deadline_section
    assert submitted_url.encode() not in deadline_section
    assert b"Upcoming bid deadlines" in response.content


@pytest.mark.django_db
def test_dashboard_deadline_queue_is_empty_for_user_without_bids(client):
    user = make_user("deadline-empty", "deadline-empty@example.com")
    workspace = make_workspace(user, "Empty workspace")
    client.force_login(user)

    response = client.get(reverse("dashboard"))

    assert response.status_code == 200
    assert b"No active bid deadlines coming up" in response.content

import hashlib
from datetime import timedelta
from urllib.parse import urlsplit

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.organizations.models import (
    Organization,
    OrganizationInvitation,
    OrganizationMembership,
)


def make_user(username, email):
    return get_user_model().objects.create_user(
        username=username,
        email=email,
        password="test-password-123",
    )


@pytest.mark.django_db
def test_owner_can_create_workspace_and_receives_owner_membership():
    owner = make_user("workspace-owner", "owner@example.com")
    client = Client()
    client.force_login(owner)

    response = client.post(
        reverse("workspace_list"),
        {
            "name": "Acme Infrastructure",
            "legal_name": "Acme Infrastructure Private Limited",
            "gstin": "22AAAAA0000A1Z5",
            "pan": "AAAAA0000A",
            "registered_state": "Madhya Pradesh",
            "registered_city": "Ujjain",
            "website": "https://example.com",
        },
    )

    organization = Organization.objects.get(name="Acme Infrastructure")
    membership = OrganizationMembership.objects.get(
        organization=organization, user=owner
    )
    assert response.status_code == 302
    assert response.url == reverse("workspace_detail", kwargs={"pk": organization.pk})
    assert organization.owner_id == owner.pk
    assert membership.role == OrganizationMembership.Role.OWNER


@pytest.mark.django_db
def test_workspace_is_not_visible_to_unrelated_user():
    owner = make_user("workspace-owner", "owner@example.com")
    outsider = make_user("outsider", "outsider@example.com")
    organization = Organization.objects.create(name="Private workspace", owner=owner)
    OrganizationMembership.objects.create(
        organization=organization,
        user=owner,
        role=OrganizationMembership.Role.OWNER,
    )

    client = Client()
    client.force_login(outsider)
    response = client.get(
        reverse("workspace_detail", kwargs={"pk": organization.pk})
    )

    assert response.status_code == 404
    assert "Private workspace" not in response.content.decode()


@pytest.mark.django_db
@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    EMAIL_HOST="smtp.example.com",
    DEFAULT_FROM_EMAIL="TenderPilot <no-reply@example.com>",
)
def test_owner_invitation_is_emailed_and_accepted_by_matching_email():
    owner = make_user("workspace-owner", "owner@example.com")
    invited_user = make_user("new-member", "member@example.com")
    organization = Organization.objects.create(name="Acme workspace", owner=owner)
    OrganizationMembership.objects.create(
        organization=organization,
        user=owner,
        role=OrganizationMembership.Role.OWNER,
    )

    owner_client = Client()
    owner_client.force_login(owner)
    response = owner_client.post(
        reverse("workspace_invite", kwargs={"pk": organization.pk}),
        {"email": "MEMBER@example.com", "role": OrganizationMembership.Role.MEMBER},
        follow=True,
    )

    invitation = OrganizationInvitation.objects.get(
        organization=organization, email="member@example.com"
    )
    invite_url = response.context["invitation_url"]
    invite_path = urlsplit(invite_url).path
    token = invite_path.split("/")[-3]

    assert response.status_code == 200
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["member@example.com"]
    assert invite_url in mail.outbox[0].body
    assert invitation.token_hash == hashlib.sha256(token.encode("utf-8")).hexdigest()
    assert token not in invitation.token_hash
    assert invitation.expires_at > timezone.now()

    invited_client = Client()
    invited_client.force_login(invited_user)
    accept_response = invited_client.post(invite_path, follow=True)

    invitation.refresh_from_db()
    membership = OrganizationMembership.objects.get(
        organization=organization, user=invited_user
    )
    assert accept_response.status_code == 200
    assert b"workspace joined" in accept_response.content.lower()
    assert invitation.accepted_by_id == invited_user.pk
    assert invitation.accepted_at is not None
    assert membership.role == OrganizationMembership.Role.MEMBER


@pytest.mark.django_db
def test_invitation_cannot_be_accepted_by_different_email():
    owner = make_user("workspace-owner", "owner@example.com")
    wrong_user = make_user("wrong-user", "wrong@example.com")
    organization = Organization.objects.create(name="Acme workspace", owner=owner)
    token = "a-secure-test-token"
    invitation = OrganizationInvitation.objects.create(
        organization=organization,
        email="invited@example.com",
        role=OrganizationMembership.Role.VIEWER,
        token_hash=hashlib.sha256(token.encode("utf-8")).hexdigest(),
        invited_by=owner,
        expires_at=timezone.now() + timedelta(days=1),
    )

    client = Client()
    client.force_login(wrong_user)
    response = client.post(
        reverse("accept_workspace_invitation", kwargs={"token": token})
    )

    invitation.refresh_from_db()
    assert response.status_code == 403
    assert invitation.accepted_at is None
    assert not OrganizationMembership.objects.filter(
        organization=organization, user=wrong_user
    ).exists()


@pytest.mark.django_db
def test_admin_can_invite_member_but_cannot_grant_admin_role():
    owner = make_user("workspace-owner", "owner@example.com")
    admin = make_user("workspace-admin", "admin@example.com")
    organization = Organization.objects.create(name="Acme workspace", owner=owner)
    OrganizationMembership.objects.create(
        organization=organization,
        user=owner,
        role=OrganizationMembership.Role.OWNER,
    )
    OrganizationMembership.objects.create(
        organization=organization,
        user=admin,
        role=OrganizationMembership.Role.ADMIN,
        invited_by=owner,
    )

    client = Client()
    client.force_login(admin)
    response = client.post(
        reverse("workspace_invite", kwargs={"pk": organization.pk}),
        {"email": "new-admin@example.com", "role": OrganizationMembership.Role.ADMIN},
        follow=True,
    )

    assert response.status_code == 200
    assert not OrganizationInvitation.objects.filter(
        organization=organization, email="new-admin@example.com"
    ).exists()


@pytest.mark.django_db
def test_expired_invitation_cannot_be_accepted():
    owner = make_user("workspace-owner", "owner@example.com")
    invitee = make_user("invitee", "invitee@example.com")
    organization = Organization.objects.create(name="Acme workspace", owner=owner)
    token = "expired-token"
    OrganizationInvitation.objects.create(
        organization=organization,
        email=invitee.email,
        role=OrganizationMembership.Role.VIEWER,
        token_hash=hashlib.sha256(token.encode("utf-8")).hexdigest(),
        invited_by=owner,
        expires_at=timezone.now() - timedelta(minutes=1),
    )

    client = Client()
    client.force_login(invitee)
    response = client.get(
        reverse("accept_workspace_invitation", kwargs={"token": token})
    )

    assert response.status_code == 410
    assert not OrganizationMembership.objects.filter(
        organization=organization, user=invitee
    ).exists()


@pytest.mark.django_db
def test_accepting_a_used_invitation_shows_existing_membership_confirmation():
    owner = make_user("workspace-owner", "owner@example.com")
    invitee = make_user("invitee", "invitee@example.com")
    organization = Organization.objects.create(name="Acme workspace", owner=owner)
    token = "used-token"
    OrganizationInvitation.objects.create(
        organization=organization,
        email=invitee.email,
        role=OrganizationMembership.Role.MEMBER,
        token_hash=hashlib.sha256(token.encode("utf-8")).hexdigest(),
        invited_by=owner,
        expires_at=timezone.now() + timedelta(days=1),
        accepted_at=timezone.now(),
        accepted_by=invitee,
    )
    OrganizationMembership.objects.create(
        organization=organization,
        user=invitee,
        role=OrganizationMembership.Role.MEMBER,
        invited_by=owner,
    )

    client = Client()
    client.force_login(invitee)
    response = client.get(
        reverse("accept_workspace_invitation", kwargs={"token": token})
    )

    assert response.status_code == 200
    assert b"already a member" in response.content.lower()
    assert reverse("workspace_detail", kwargs={"pk": organization.pk}).encode() in response.content


@pytest.mark.django_db
def test_auth_login_page_preserves_invitation_next_parameter():
    client = Client()
    response = client.get(
        reverse("auth_login"),
        {"next": "/workspaces/invitations/example-token/accept/"},
    )

    assert response.status_code == 200
    assert b"Create an account" in response.content
    assert b"next=" in response.content



@pytest.mark.django_db
@override_settings(
    SUPABASE_REQUIRE_PILOT_INVITATION=True,
    SUPABASE_PILOT_OWNER_EMAILS=("pilot-owner@example.com",),
)
def test_pilot_member_cannot_create_a_new_workspace():
    owner = make_user("pilot-owner", "pilot-owner@example.com")
    member = make_user("pilot-member", "member@example.com")
    organization = Organization.objects.create(name="Pilot workspace", owner=owner)
    OrganizationMembership.objects.create(
        organization=organization,
        user=owner,
        role=OrganizationMembership.Role.OWNER,
    )
    OrganizationMembership.objects.create(
        organization=organization,
        user=member,
        role=OrganizationMembership.Role.MEMBER,
        invited_by=owner,
    )

    client = Client()
    client.force_login(member)
    response = client.get(reverse("workspace_list"))

    assert response.status_code == 200
    assert b"Workspace creation is owner-managed" in response.content
    assert b"Create workspace" not in response.content

    response = client.post(
        reverse("workspace_list"),
        {
            "name": "Unapproved workspace",
            "legal_name": "Unapproved workspace private limited",
        },
    )

    assert response.status_code == 403
    assert b"designated pilot owners" in response.content
    assert not Organization.objects.filter(name="Unapproved workspace").exists()
    assert OrganizationMembership.objects.filter(
        organization=organization, user=member
    ).exists()


@pytest.mark.django_db
@override_settings(
    SUPABASE_REQUIRE_PILOT_INVITATION=True,
    SUPABASE_PILOT_OWNER_EMAILS=("PILOT-OWNER@example.com",),
)
def test_bootstrap_pilot_owner_can_create_workspace():
    owner = make_user("pilot-owner", "pilot-owner@example.com")
    client = Client()
    client.force_login(owner)

    response = client.post(
        reverse("workspace_list"),
        {
            "name": "Approved pilot workspace",
            "legal_name": "Approved pilot workspace private limited",
        },
    )

    organization = Organization.objects.get(name="Approved pilot workspace")
    membership = OrganizationMembership.objects.get(
        organization=organization,
        user=owner,
    )
    assert response.status_code == 302
    assert response.url == reverse("workspace_detail", kwargs={"pk": organization.pk})
    assert organization.owner_id == owner.pk
    assert membership.role == OrganizationMembership.Role.OWNER

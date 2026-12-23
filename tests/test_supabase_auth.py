import json
import uuid
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.test import Client, override_settings
from django.urls import reverse

from apps.organizations.models import SupabaseIdentity


@pytest.fixture
def verified_supabase_user():
    return {
        "id": str(uuid.uuid4()),
        "email": "tenderpilot.user@example.com",
        "email_confirmed_at": "2026-12-21T10:00:00Z",
        "user_metadata": {"full_name": "Tender Pilot"},
    }


@pytest.mark.django_db
def test_verified_supabase_user_creates_local_user_and_session(
    settings, verified_supabase_user
):
    settings.SUPABASE_REQUIRE_EMAIL_VERIFICATION = True
    client = Client()
    with patch(
        "apps.core.auth_views.fetch_supabase_user",
        return_value=verified_supabase_user,
    ):
        response = client.post(
            "/auth/session/",
            data=json.dumps({"access_token": "test-access-token"}),
            content_type="application/json",
        )

    assert response.status_code == 200
    assert response.json()["authenticated"] is True
    user = get_user_model().objects.get(email="tenderpilot.user@example.com")
    assert user.first_name == "Tender"
    assert user.last_name == "Pilot"
    assert not user.has_usable_password()
    assert SupabaseIdentity.objects.get(user=user).supabase_user_id == uuid.UUID(
        verified_supabase_user["id"]
    )
    assert "_auth_user_id" in client.session


@pytest.mark.django_db
def test_existing_user_is_not_auto_linked_by_email_and_foreign_keys_remain(
    settings, verified_supabase_user
):
    from apps.organizations.models import Organization

    User = get_user_model()
    existing = User.objects.create_user(
        username="legacy-user",
        email="tenderpilot.user@example.com",
        password="legacy-local-password",
    )
    organization = Organization.objects.create(name="Legacy workspace", owner=existing)
    settings.SUPABASE_REQUIRE_EMAIL_VERIFICATION = True
    with patch(
        "apps.core.auth_views.fetch_supabase_user",
        return_value=verified_supabase_user,
    ):
        response = Client().post(
            "/auth/session/",
            data=json.dumps({"access_token": "test-access-token"}),
            content_type="application/json",
        )

    assert response.status_code == 200
    identity = SupabaseIdentity.objects.get(
        supabase_user_id=uuid.UUID(verified_supabase_user["id"])
    )
    assert identity.user_id != existing.pk
    assert User.objects.filter(email="tenderpilot.user@example.com").count() == 2
    assert existing.has_usable_password()
    organization.refresh_from_db()
    assert organization.owner_id == existing.pk

@pytest.mark.django_db
def test_unverified_email_is_rejected(settings, verified_supabase_user):
    settings.SUPABASE_REQUIRE_EMAIL_VERIFICATION = True
    verified_supabase_user["email_confirmed_at"] = None
    client = Client()
    with patch(
        "apps.core.auth_views.fetch_supabase_user",
        return_value=verified_supabase_user,
    ):
        response = client.post(
            "/auth/session/",
            data=json.dumps({"access_token": "test-access-token"}),
            content_type="application/json",
        )

    assert response.status_code == 403
    assert get_user_model().objects.count() == 0


@pytest.mark.django_db
def test_privileged_local_user_is_not_auto_linked_by_email(
    settings, verified_supabase_user
):
    User = get_user_model()
    admin = User.objects.create_superuser(
        username="admin",
        email="tenderpilot.user@example.com",
        password="admin-local-password",
    )
    settings.SUPABASE_REQUIRE_EMAIL_VERIFICATION = True
    with patch(
        "apps.core.auth_views.fetch_supabase_user",
        return_value=verified_supabase_user,
    ):
        response = Client().post(
            "/auth/session/",
            data=json.dumps({"access_token": "test-access-token"}),
            content_type="application/json",
        )

    assert response.status_code == 200
    identity = SupabaseIdentity.objects.get(
        supabase_user_id=uuid.UUID(verified_supabase_user["id"])
    )
    assert identity.user_id != admin.pk
    assert admin.is_staff and admin.is_superuser
    assert admin.has_usable_password()
    new_user = identity.user
    assert not new_user.is_staff and not new_user.is_superuser
    assert not new_user.has_usable_password()
    assert get_user_model().objects.filter(
        email="tenderpilot.user@example.com"
    ).count() == 2


@pytest.mark.django_db
def test_auth_page_renders_csrf_token():
    client = Client(enforce_csrf_checks=True)
    response = client.get("/auth/login/")
    assert response.status_code == 200
    assert b'name="csrfmiddlewaretoken"' in response.content
    assert "csrftoken" in client.cookies

@pytest.mark.django_db
def test_new_pilot_identity_requires_an_active_workspace_invitation(
    settings, verified_supabase_user
):
    settings.SUPABASE_REQUIRE_EMAIL_VERIFICATION = True
    settings.SUPABASE_REQUIRE_PILOT_INVITATION = True
    settings.SUPABASE_PILOT_OWNER_EMAILS = ("pilot-owner@example.com",)
    with patch(
        "apps.core.auth_views.fetch_supabase_user",
        return_value=verified_supabase_user,
    ):
        response = Client().post(
            "/auth/session/",
            data=json.dumps({"access_token": "test-access-token"}),
            content_type="application/json",
        )

    assert response.status_code == 403
    assert "workspace owner" in response.json()["error"]
    assert get_user_model().objects.count() == 0
    assert SupabaseIdentity.objects.count() == 0


@pytest.mark.django_db
def test_active_workspace_invitation_allows_new_pilot_identity(
    settings, verified_supabase_user
):
    from datetime import timedelta

    from django.utils import timezone

    from apps.organizations.models import Organization, OrganizationInvitation

    User = get_user_model()
    owner = User.objects.create_user(
        username="pilot-owner",
        email="pilot-owner@example.com",
        password="test-password-123",
    )
    organization = Organization.objects.create(name="Pilot workspace", owner=owner)
    OrganizationInvitation.objects.create(
        organization=organization,
        email=verified_supabase_user["email"],
        role="member",
        token_hash="a" * 64,
        invited_by=owner,
        expires_at=timezone.now() + timedelta(days=1),
    )
    settings.SUPABASE_REQUIRE_EMAIL_VERIFICATION = True
    settings.SUPABASE_REQUIRE_PILOT_INVITATION = True
    settings.SUPABASE_PILOT_OWNER_EMAILS = ("pilot-owner@example.com",)

    with patch(
        "apps.core.auth_views.fetch_supabase_user",
        return_value=verified_supabase_user,
    ):
        response = Client().post(
            "/auth/session/",
            data=json.dumps({"access_token": "test-access-token"}),
            content_type="application/json",
        )

    assert response.status_code == 200
    assert SupabaseIdentity.objects.filter(
        user__email=verified_supabase_user["email"]
    ).exists()


@pytest.mark.django_db
def test_expired_or_used_workspace_invitation_does_not_grant_pilot_access(
    settings, verified_supabase_user
):
    import hashlib
    from datetime import timedelta

    from django.utils import timezone

    from apps.organizations.models import Organization, OrganizationInvitation

    owner = get_user_model().objects.create_user(
        username="pilot-owner",
        email="pilot-owner@example.com",
        password="test-password-123",
    )
    organization = Organization.objects.create(name="Pilot workspace", owner=owner)
    OrganizationInvitation.objects.create(
        organization=organization,
        email=verified_supabase_user["email"],
        role="member",
        token_hash=hashlib.sha256(b"used-invite").hexdigest(),
        invited_by=owner,
        expires_at=timezone.now() + timedelta(days=1),
        accepted_at=timezone.now(),
    )
    settings.SUPABASE_REQUIRE_EMAIL_VERIFICATION = True
    settings.SUPABASE_REQUIRE_PILOT_INVITATION = True
    settings.SUPABASE_PILOT_OWNER_EMAILS = ("pilot-owner@example.com",)

    with patch(
        "apps.core.auth_views.fetch_supabase_user",
        return_value=verified_supabase_user,
    ):
        response = Client().post(
            "/auth/session/",
            data=json.dumps({"access_token": "test-access-token"}),
            content_type="application/json",
        )

    assert response.status_code == 403
    assert get_user_model().objects.count() == 1
    assert SupabaseIdentity.objects.count() == 0


@pytest.mark.django_db
def test_configured_pilot_owner_can_provision_first_account(
    settings, verified_supabase_user
):
    settings.SUPABASE_REQUIRE_EMAIL_VERIFICATION = True
    settings.SUPABASE_REQUIRE_PILOT_INVITATION = True
    settings.SUPABASE_PILOT_OWNER_EMAILS = (verified_supabase_user["email"].upper(),)

    with patch(
        "apps.core.auth_views.fetch_supabase_user",
        return_value=verified_supabase_user,
    ):
        response = Client().post(
            "/auth/session/",
            data=json.dumps({"access_token": "test-access-token"}),
            content_type="application/json",
        )

    assert response.status_code == 200
    assert SupabaseIdentity.objects.filter(
        user__email=verified_supabase_user["email"]
    ).exists()


@pytest.mark.django_db
def test_existing_supabase_identity_keeps_access_without_a_new_invitation(
    settings, verified_supabase_user
):
    User = get_user_model()
    existing = User.objects.create_user(
        username="existing-pilot-user",
        email=verified_supabase_user["email"],
        password="test-password-123",
    )
    SupabaseIdentity.objects.create(
        user=existing,
        supabase_user_id=uuid.UUID(verified_supabase_user["id"]),
    )
    settings.SUPABASE_REQUIRE_EMAIL_VERIFICATION = True
    settings.SUPABASE_REQUIRE_PILOT_INVITATION = True
    settings.SUPABASE_PILOT_OWNER_EMAILS = ()

    with patch(
        "apps.core.auth_views.fetch_supabase_user",
        return_value=verified_supabase_user,
    ):
        response = Client().post(
            "/auth/session/",
            data=json.dumps({"access_token": "test-access-token"}),
            content_type="application/json",
        )

    assert response.status_code == 200
    assert SupabaseIdentity.objects.filter(user=existing).count() == 1
    assert get_user_model().objects.count() == 1


def test_signup_page_explains_invitation_requirement(settings):
    settings.SUPABASE_REQUIRE_PILOT_INVITATION = True
    response = Client().get("/auth/signup/")

    assert response.status_code == 200
    assert b"invite-only pilot" in response.content
    assert b"exact work email" in response.content



@pytest.mark.django_db
@override_settings(
    SUPABASE_URL="https://tenderpilot-test.supabase.co",
    SUPABASE_PUBLISHABLE_KEY="sb_publishable_test_key",
)
def test_shared_workspace_layout_always_loads_supabase_session_controls():
    user = get_user_model().objects.create_user(
        username="workspace-user",
        email="workspace-user@example.com",
        password="test-password-123",
    )
    client = Client()
    client.force_login(user)

    response = client.get(reverse("workspace_list"))

    assert response.status_code == 200
    assert b"window.TENDERPILOT_SUPABASE" in response.content
    assert b"/static/js/supabase-auth.js" in response.content
    assert b'data-django-authenticated="true"' in response.content
    assert b'method="post" action="/auth/logout/"' in response.content
    assert b"data-auth-logout" in response.content


@pytest.mark.django_db
def test_server_side_logout_form_clears_session_without_javascript():
    user = get_user_model().objects.create_user(
        username="logout-user",
        email="logout-user@example.com",
        password="test-password-123",
    )
    client = Client()
    client.force_login(user)

    response = client.post(reverse("auth_logout"), follow=True)

    assert response.status_code == 200
    assert response.redirect_chain == [(reverse("auth_login"), 302)]
    assert "_auth_user_id" not in client.session
    assert b"Welcome back" in response.content

import json
import uuid
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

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

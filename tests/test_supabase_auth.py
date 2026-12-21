import time
from types import SimpleNamespace
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from django.contrib.auth import get_user_model
from django.test import Client, override_settings
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.test import APIRequestFactory

from apps.authentication.authentication import SupabaseJWTAuthentication
from apps.authentication.models import SupabaseIdentity


SUPABASE_URL = "https://tenderpilot-test.supabase.co"


@pytest.fixture
def jwt_keys():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()
    subject = str(uuid4())

    def issue(**overrides):
        now = int(time.time())
        claims = {
            "iss": SUPABASE_URL + "/auth/v1",
            "aud": "authenticated",
            "sub": subject,
            "role": "authenticated",
            "email": "owner@example.com",
            "iat": now,
            "exp": now + 600,
        }
        claims.update(overrides)
        return jwt.encode(
            claims,
            private_key,
            algorithm="RS256",
            headers={"kid": "tenderpilot-test-key"},
        )

    return public_key, subject, issue


def patch_jwks(monkeypatch, public_key):
    class FakeJwkClient:
        def get_signing_key_from_jwt(self, token):
            return SimpleNamespace(key=public_key)

    monkeypatch.setattr(
        "apps.authentication.authentication._get_jwk_client",
        lambda url: FakeJwkClient(),
    )


@pytest.mark.django_db
@override_settings(SUPABASE_URL=SUPABASE_URL)
def test_supabase_user_is_provisioned_without_email_linking(jwt_keys, monkeypatch):
    public_key, subject, issue = jwt_keys
    patch_jwks(monkeypatch, public_key)

    legacy_user = get_user_model().objects.create_user(
        username="legacy-account",
        email="owner@example.com",
        password="existing-django-password",
    )
    request = APIRequestFactory().get(
        "/api/auth/me/",
        HTTP_AUTHORIZATION="Bearer " + issue(),
    )

    user, claims = SupabaseJWTAuthentication().authenticate(request)

    assert user.pk != legacy_user.pk
    assert user.email == "owner@example.com"
    assert user.is_active
    assert not user.has_usable_password()
    assert str(SupabaseIdentity.objects.get(user=user).supabase_user_id) == subject
    assert claims["sub"] == subject


@pytest.mark.django_db
@override_settings(SUPABASE_URL=SUPABASE_URL)
def test_repeated_sign_in_reuses_same_django_identity(jwt_keys, monkeypatch):
    public_key, subject, issue = jwt_keys
    patch_jwks(monkeypatch, public_key)
    authenticator = SupabaseJWTAuthentication()

    first = authenticator.authenticate(
        APIRequestFactory().get("/", HTTP_AUTHORIZATION="Bearer " + issue())
    )[0]
    second = authenticator.authenticate(
        APIRequestFactory().get("/", HTTP_AUTHORIZATION="Bearer " + issue())
    )[0]

    assert first.pk == second.pk
    assert SupabaseIdentity.objects.filter(supabase_user_id=subject).count() == 1


@pytest.mark.django_db
@override_settings(SUPABASE_URL=SUPABASE_URL)
def test_invalid_audience_is_rejected(jwt_keys, monkeypatch):
    public_key, _subject, issue = jwt_keys
    patch_jwks(monkeypatch, public_key)
    request = APIRequestFactory().get(
        "/", HTTP_AUTHORIZATION="Bearer " + issue(aud="wrong-audience")
    )

    with pytest.raises(AuthenticationFailed):
        SupabaseJWTAuthentication().authenticate(request)


@pytest.mark.django_db
@override_settings(SUPABASE_URL=SUPABASE_URL)
def test_inactive_local_user_is_rejected(jwt_keys, monkeypatch):
    public_key, _subject, issue = jwt_keys
    patch_jwks(monkeypatch, public_key)
    request = APIRequestFactory().get(
        "/", HTTP_AUTHORIZATION="Bearer " + issue()
    )
    user, _claims = SupabaseJWTAuthentication().authenticate(request)
    user.is_active = False
    user.save(update_fields=["is_active"])

    with pytest.raises(AuthenticationFailed):
        SupabaseJWTAuthentication().authenticate(request)


@override_settings(
    SUPABASE_URL=SUPABASE_URL,
    SUPABASE_PUBLISHABLE_KEY="sb_publishable_test_key",
)
def test_django_serves_supabase_auth_page():
    response = Client().get("/auth/")

    assert response.status_code == 200
    assert b"sb_publishable_test_key" in response.content
    assert b"@supabase/supabase-js" in response.content

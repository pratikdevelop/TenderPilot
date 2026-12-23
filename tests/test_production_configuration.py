import pytest

from apps.core.production import production_configuration_errors


@pytest.fixture
def production_values():
    return {
        "SECRET_KEY": "production-only-test-secret-" + ("x" * 40),
        "ALLOWED_HOSTS": ["app.example.com"],
        "CSRF_TRUSTED_ORIGINS": ["https://app.example.com"],
        "SUPABASE_URL": "https://project-ref.supabase.co",
        "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_test_key",
        "SUPABASE_REQUIRE_EMAIL_VERIFICATION": True,
        "SUPABASE_REQUIRE_PILOT_INVITATION": True,
        "SUPABASE_PILOT_OWNER_EMAILS": ["pilot-owner@example.com"],
        "SUPABASE_AUTH_TIMEOUT": 8,
        "SUPABASE_DJANGO_SESSION_AGE": 3300,
        "SECURE_SSL_REDIRECT": True,
        "SESSION_COOKIE_SECURE": True,
        "CSRF_COOKIE_SECURE": True,
    }


def test_complete_production_environment_has_no_blockers(production_values):
    assert production_configuration_errors(production_values) == []


@pytest.mark.parametrize(
    ("key", "value", "message"),
    [
        ("SECRET_KEY", "short", "at least 50 characters"),
        ("ALLOWED_HOSTS", ["*"], "must not contain a wildcard"),
        ("CSRF_TRUSTED_ORIGINS", ["http://app.example.com"], "must use HTTPS"),
        ("SUPABASE_URL", "http://project-ref.supabase.co", "valid HTTPS"),
        ("SUPABASE_PUBLISHABLE_KEY", "sb_secret_do_not_use", "never a secret"),
        ("SUPABASE_REQUIRE_EMAIL_VERIFICATION", False, "must remain enabled"),
        ("SUPABASE_REQUIRE_PILOT_INVITATION", False, "must require a pilot-owner"),
        ("SUPABASE_PILOT_OWNER_EMAILS", [], "at least one approved bootstrap owner"),
        ("SUPABASE_AUTH_TIMEOUT", 0, "between 1 and 30 seconds"),
        ("SUPABASE_DJANGO_SESSION_AGE", 60, "between 600 and 86400 seconds"),
        ("SECURE_SSL_REDIRECT", False, "must be enabled"),
        ("SESSION_COOKIE_SECURE", False, "session cookies must be Secure"),
        ("CSRF_COOKIE_SECURE", False, "CSRF cookies must be Secure"),
    ],
)
def test_production_environment_rejects_unsafe_configuration(
    production_values, key, value, message
):
    production_values[key] = value
    errors = production_configuration_errors(production_values)
    assert any(message in error for error in errors)

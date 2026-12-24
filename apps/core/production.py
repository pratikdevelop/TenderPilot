"""Pure validation helpers for production-only deployment configuration."""
from urllib.parse import urlsplit


def production_configuration_errors(values):
    """Return actionable problems that must be fixed before serving production traffic."""
    errors = []
    secret_key = values.get("SECRET_KEY", "")
    if not isinstance(secret_key, str) or len(secret_key) < 50:
        errors.append("DJANGO_SECRET_KEY must contain at least 50 characters.")

    allowed_hosts = values.get("ALLOWED_HOSTS") or []
    if not allowed_hosts:
        errors.append("DJANGO_ALLOWED_HOSTS must contain the production hostnames.")
    elif "*" in allowed_hosts:
        errors.append("DJANGO_ALLOWED_HOSTS must not contain a wildcard.")

    csrf_origins = values.get("CSRF_TRUSTED_ORIGINS") or []
    if not csrf_origins:
        errors.append("DJANGO_CSRF_TRUSTED_ORIGINS must contain the HTTPS site origin.")
    elif any(not origin.startswith("https://") for origin in csrf_origins):
        errors.append("Every production CSRF trusted origin must use HTTPS.")

    supabase_url = values.get("SUPABASE_URL", "")
    try:
        parsed_url = urlsplit(supabase_url)
        valid_url = (
            parsed_url.scheme == "https" and bool(parsed_url.netloc)
            and not parsed_url.username and not parsed_url.password
            and not parsed_url.query and not parsed_url.fragment
        )
    except (TypeError, ValueError):
        valid_url = False
    if not valid_url:
        errors.append("SUPABASE_URL must be a valid HTTPS project URL.")

    publishable_key = values.get("SUPABASE_PUBLISHABLE_KEY", "")
    lowered_key = publishable_key.lower() if isinstance(publishable_key, str) else ""
    if not publishable_key:
        errors.append("SUPABASE_PUBLISHABLE_KEY is required.")
    elif lowered_key.startswith("sb_secret_") or "service_role" in lowered_key:
        errors.append("Use a Supabase publishable/anon key, never a secret or service_role key.")

    if not values.get("SUPABASE_REQUIRE_EMAIL_VERIFICATION", False):
        errors.append("Email verification must remain enabled in production.")
    if not values.get("SUPABASE_REQUIRE_PILOT_INVITATION", False):
        errors.append(
            "New application accounts must require a pilot-owner allowlist or active workspace invitation."
        )
    pilot_owner_emails = values.get("SUPABASE_PILOT_OWNER_EMAILS") or []
    if not pilot_owner_emails:
        errors.append(
            "SUPABASE_PILOT_OWNER_EMAILS must contain at least one approved bootstrap owner email."
        )
    elif any(
        not isinstance(email, str) or "@" not in email or email != email.strip()
        for email in pilot_owner_emails
    ):
        errors.append("SUPABASE_PILOT_OWNER_EMAILS must contain valid normalized email addresses.")
    auth_timeout = values.get("SUPABASE_AUTH_TIMEOUT", 0)
    if not isinstance(auth_timeout, int) or not 1 <= auth_timeout <= 30:
        errors.append("SUPABASE_AUTH_TIMEOUT must be between 1 and 30 seconds.")
    session_age = values.get("SUPABASE_DJANGO_SESSION_AGE", 0)
    if not isinstance(session_age, int) or not 600 <= session_age <= 86400:
        errors.append("SUPABASE_DJANGO_SESSION_AGE must be between 600 and 86400 seconds.")

    if not values.get("SECURE_SSL_REDIRECT", False):
        errors.append("DJANGO_SECURE_SSL_REDIRECT must be enabled in production.")
    if not values.get("SESSION_COOKIE_SECURE", False):
        errors.append("Production session cookies must be Secure.")
    if not values.get("CSRF_COOKIE_SECURE", False):
        errors.append("Production CSRF cookies must be Secure.")
    return errors

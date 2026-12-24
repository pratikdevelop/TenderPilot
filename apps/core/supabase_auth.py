"""Server-side verification and local-user mapping for Supabase Auth."""
import json
import uuid
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.organizations.models import OrganizationInvitation, SupabaseIdentity


class SupabaseAuthError(Exception):
    """Base exception for Supabase authentication integration errors."""


class InvalidSupabaseToken(SupabaseAuthError):
    """The access token is invalid, expired, or not accepted by Supabase Auth."""


class SupabaseAuthUnavailable(SupabaseAuthError):
    """Supabase Auth could not be reached or is not configured."""


class EmailNotVerified(SupabaseAuthError):
    """Email confirmation is required but has not been completed."""


class IdentityConflict(SupabaseAuthError):
    """An identity cannot be linked safely to a local Django user."""


class PilotAccessRequired(SupabaseAuthError):
    """A new identity has no approved pilot-owner or workspace invitation."""


def fetch_supabase_user(access_token):
    """Verify a token with Supabase Auth and return its current user record.

    Calling /auth/v1/user instead of trusting decoded JWT claims works with both
    asymmetric and legacy symmetric signing-key projects.
    """
    if not settings.SUPABASE_URL or not settings.SUPABASE_PUBLISHABLE_KEY:
        raise SupabaseAuthUnavailable(
            "Supabase Auth is not configured. Set SUPABASE_URL and "
            "SUPABASE_PUBLISHABLE_KEY in .env."
        )
    if not isinstance(access_token, str) or not access_token or len(access_token) > 8192:
        raise InvalidSupabaseToken("A valid Supabase access token is required.")

    request = Request(
        settings.SUPABASE_URL + "/auth/v1/user",
        headers={
            "apikey": settings.SUPABASE_PUBLISHABLE_KEY,
            "Authorization": "Bearer " + access_token,
            "Accept": "application/json",
        },
        method="GET",
    )
    try:
        with urlopen(request, timeout=settings.SUPABASE_AUTH_TIMEOUT) as response:
            raw_body = response.read(256 * 1024 + 1)
        if len(raw_body) > 256 * 1024:
            raise SupabaseAuthUnavailable("Supabase Auth returned an unexpectedly large response.")
        user_data = json.loads(raw_body.decode("utf-8"))
    except HTTPError as exc:
        if exc.code in (400, 401, 403):
            raise InvalidSupabaseToken("Supabase rejected this access token.") from exc
        raise SupabaseAuthUnavailable("Supabase Auth returned a server error.") from exc
    except (URLError, TimeoutError, OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SupabaseAuthUnavailable("Could not reach Supabase Auth. Try again shortly.") from exc

    if not isinstance(user_data, dict) or not user_data.get("id"):
        raise InvalidSupabaseToken("Supabase did not return a valid user.")
    return user_data


def _verified_email(user_data):
    email = user_data.get("email")
    if not isinstance(email, str) or not email.strip():
        raise IdentityConflict("This TenderPilot account requires a verified email address.")
    confirmed = bool(user_data.get("email_confirmed_at") or user_data.get("confirmed_at"))
    if settings.SUPABASE_REQUIRE_EMAIL_VERIFICATION and not confirmed:
        raise EmailNotVerified("Please confirm your email address before continuing.")
    return email.strip().lower()


def _display_name_parts(user_data):
    metadata = user_data.get("user_metadata") or {}
    if not isinstance(metadata, dict):
        metadata = {}
    full_name = str(metadata.get("full_name") or metadata.get("name") or "").strip()
    parts = full_name.split(maxsplit=1)
    return (parts[0][:150] if parts else "", parts[1][:150] if len(parts) > 1 else "")


def _pilot_access_allowed(email):
    """Allow initial owners or users with a live, unused workspace invitation."""
    owner_emails = {
        value.strip().casefold()
        for value in getattr(settings, "SUPABASE_PILOT_OWNER_EMAILS", ())
        if isinstance(value, str) and value.strip()
    }
    if email.casefold() in owner_emails:
        return True

    return OrganizationInvitation.objects.filter(
        email__iexact=email,
        accepted_at__isnull=True,
        expires_at__gt=timezone.now(),
    ).exists()


def get_or_create_django_user(user_data):
    """Map a verified Supabase UUID to a Django User without changing FK relations."""
    User = get_user_model()
    email = _verified_email(user_data)
    try:
        supabase_user_id = uuid.UUID(str(user_data["id"]))
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise InvalidSupabaseToken("Supabase returned an invalid user identifier.") from exc

    try:
        with transaction.atomic():
            identity = (
                SupabaseIdentity.objects.select_related("user")
                .filter(supabase_user_id=supabase_user_id)
                .first()
            )
            if identity:
                user = identity.user
                if not user.is_active:
                    raise IdentityConflict("This TenderPilot account is inactive.")
                if user.email != email:
                    user.email = email
                    user.save(update_fields=["email"])
                return user

            if (
                settings.SUPABASE_REQUIRE_PILOT_INVITATION
                and not _pilot_access_allowed(email)
            ):
                raise PilotAccessRequired(
                    "This email is not approved for the TenderPilot pilot yet. "
                    "Ask a workspace owner for an invitation."
                )

            # A matching email is not proof that this Supabase identity owns
            # an existing TenderPilot account. Provision a separate Django user;
            # linking legacy accounts requires a dedicated, dual-auth flow.
            first_name, last_name = _display_name_parts(user_data)
            user = User._default_manager.create_user(
                username="supabase_" + supabase_user_id.hex,
                email=email,
                first_name=first_name,
                last_name=last_name,
            )
            user.set_unusable_password()
            user.save(update_fields=["password"])

            SupabaseIdentity.objects.create(
                user=user,
                supabase_user_id=supabase_user_id,
            )
            return user
    except IntegrityError as exc:
        identity = (
            SupabaseIdentity.objects.select_related("user")
            .filter(supabase_user_id=supabase_user_id)
            .first()
        )
        if identity and identity.user.is_active:
            return identity.user
        raise IdentityConflict("Could not safely link this identity. Please retry.") from exc

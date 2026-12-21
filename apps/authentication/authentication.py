"""DRF authentication for Supabase asymmetric access tokens."""
from functools import lru_cache
from uuid import UUID, uuid4

import jwt
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed

from .models import SupabaseIdentity


ASYMMETRIC_JWT_ALGORITHMS = ("ES256", "RS256", "EdDSA")


@lru_cache(maxsize=4)
def _get_jwk_client(jwks_url):
    # Keep the cached key set short-lived so Supabase key rotation is picked up.
    return jwt.PyJWKClient(jwks_url, cache_jwk_set=True, lifespan=300)


def _get_or_create_local_user(supabase_user_id, email):
    try:
        identity = SupabaseIdentity.objects.select_related("user").get(
            supabase_user_id=supabase_user_id
        )
    except SupabaseIdentity.DoesNotExist:
        try:
            with transaction.atomic():
                user = get_user_model().objects.create_user(
                    username="supabase_" + uuid4().hex,
                    email=email or "",
                    password=None,
                )
                identity = SupabaseIdentity.objects.create(
                    user=user,
                    supabase_user_id=supabase_user_id,
                )
        except IntegrityError:
            # Two simultaneous first sign-ins may race on the unique Supabase UUID.
            identity = SupabaseIdentity.objects.select_related("user").get(
                supabase_user_id=supabase_user_id
            )

    user = identity.user
    if not user.is_active:
        raise AuthenticationFailed("This TenderPilot account is inactive.")

    if email and user.email != email:
        user.email = email
        user.save(update_fields=["email"])
    return user


class SupabaseJWTAuthentication(BaseAuthentication):
    """Authenticate Bearer access tokens issued by this Supabase project."""

    www_authenticate_realm = "api"

    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts:
            return None
        if parts[0].lower() != b"bearer":
            return None
        if len(parts) != 2:
            raise AuthenticationFailed("Invalid Authorization header.")

        try:
            token = parts[1].decode("ascii")
        except UnicodeDecodeError as exc:
            raise AuthenticationFailed("Invalid Authorization header.") from exc

        project_url = settings.SUPABASE_URL.rstrip("/")
        if not project_url:
            raise AuthenticationFailed("Supabase authentication is not configured.")

        jwks_url = project_url + "/auth/v1/.well-known/jwks.json"
        issuer = project_url + "/auth/v1"
        try:
            signing_key = _get_jwk_client(jwks_url).get_signing_key_from_jwt(token).key
            claims = jwt.decode(
                token,
                signing_key,
                algorithms=list(ASYMMETRIC_JWT_ALGORITHMS),
                audience="authenticated",
                issuer=issuer,
                options={"require": ["exp", "iat", "sub", "iss", "aud"]},
                leeway=30,
            )
            supabase_user_id = UUID(str(claims["sub"]))
        except (jwt.PyJWTError, KeyError, TypeError, ValueError, OSError) as exc:
            raise AuthenticationFailed("Invalid or expired Supabase access token.") from exc

        # Anonymous Supabase sessions are not application users.
        if claims.get("role") != "authenticated" or claims.get("is_anonymous") is True:
            raise AuthenticationFailed("A non-anonymous authenticated user is required.")

        email = claims.get("email")
        if not isinstance(email, str):
            email = ""

        user = _get_or_create_local_user(supabase_user_id, email)
        return user, claims

    def authenticate_header(self, request):
        return 'Bearer realm="{}"'.format(self.www_authenticate_realm)

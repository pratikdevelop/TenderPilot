# Supabase Auth with Django templates

TenderPilot uses Supabase Auth for email/password authentication and Django's existing user model for application ownership, permissions, admin and foreign-key relationships.

## Architecture

1. Django templates load the official Supabase JavaScript SDK (pinned to 2.120.1).
2. Supabase handles registration, sign-in, email verification, password recovery and token refresh using PKCE.
3. The browser sends the Supabase access token to POST /auth/session/.
4. Django asks Supabase Auth to validate that token at /auth/v1/user using the project's publishable key and the user's bearer token.
5. Django maps the verified Supabase UUID to apps.organizations.models.SupabaseIdentity and an existing or newly provisioned Django User.
6. Django creates a short-lived Django session. Existing Organization.owner and Bid.created_by foreign keys remain unchanged.

The access token is not stored in Django's database or session. The browser SDK retains and refreshes the Supabase session. On token refresh it re-establishes the Django session. The Django bridge session defaults to 55 minutes.

## 1. Configure environment variables

Copy values from Supabase Dashboard -> Project Settings -> API (or API Keys):

- Project URL: https://YOUR_PROJECT_REF.supabase.co
- Publishable key: sb_publishable_... (or the legacy anon key)

Add to .env:

    SUPABASE_URL=https://YOUR_PROJECT_REF.supabase.co
    SUPABASE_PUBLISHABLE_KEY=sb_publishable_YOUR_KEY
    SUPABASE_REQUIRE_EMAIL_VERIFICATION=true
    SUPABASE_AUTH_TIMEOUT=8
    SUPABASE_DJANGO_SESSION_AGE=3300

Never use an sb_secret_... or service_role key in browser settings, templates, HTML or JavaScript. A publishable key is intended to be public; authorization still depends on verified user tokens and Django permissions.

## 2. Configure Supabase Auth redirect URLs

In Supabase Dashboard -> Authentication -> URL Configuration:

- Set Site URL to http://127.0.0.1:8000
- Add http://127.0.0.1:8000/auth/callback/
- Add http://localhost:8000/auth/callback/
- Add http://127.0.0.1:8000/auth/reset-password/
- Add http://localhost:8000/auth/reset-password/

For a deployed site, add the exact HTTPS callback and reset URLs and set the production Site URL. Do not use broad wildcard redirect URLs in production. Keep email confirmations enabled. The browser SDK completes the PKCE code exchange after Supabase redirects to these URLs.

## 3. Apply the migration and run the app

    git switch deployment
    git pull --ff-only origin deployment
    source .venv/bin/activate
    uv sync --active --all-groups --extra ai
    python manage.py migrate
    python manage.py check
    python manage.py runserver

Open http://127.0.0.1:8000/auth/signup/ and register with an email address. Confirm the email, then sign in at http://127.0.0.1:8000/auth/login/. The dashboard is at /dashboard/.

Supabase users are mirrored to Django User and mapped through SupabaseIdentity. Newly provisioned users receive an unusable Django password; password management remains with Supabase Auth.

## 4. Existing local Django users

When a verified Supabase user signs in:

- If a SupabaseIdentity already exists, Django uses that exact linked User.
- If no mapping exists, Django provisions a new User with an unusable password, even when an older Django account has the same email address, only when the pilot gate allows the verified email.
- In production, the pilot gate allows only addresses in `SUPABASE_PILOT_OWNER_EMAILS` or addresses with a non-expired, unused workspace invitation.
- A matching email is not treated as proof of account ownership. Existing users, including staff and superusers, are never automatically linked by email.
- For the first owner, add the email to `SUPABASE_PILOT_OWNER_EMAILS` before signup. For additional members, create the workspace invitation first; they must sign up and verify using that exact address, then accept the workspace invitation.

No existing User row is replaced and no Organization.owner or Bid.created_by foreign key is rewritten. Linking a legacy account should be implemented as a separate, explicit flow that requires the user to authenticate to both the existing Django account and the Supabase account.

## 5. Authentication routes

- GET /auth/signup/ — registration form
- GET /auth/login/ — sign-in form
- GET /auth/forgot-password/ — request a recovery email
- GET /auth/reset-password/ — complete password recovery
- GET /auth/callback/ — PKCE/email confirmation callback
- POST /auth/session/ — verify Supabase access token and establish a Django session
- POST /auth/logout/ — clear the Django session
- GET /api/me/ — current Django user

POST endpoints require Django CSRF protection. DRF uses SessionAuthentication; HTTP Basic authentication is not enabled for API requests.

## Security notes

- Django validates every session-exchange token against Supabase Auth's user endpoint. It does not merely decode the JWT or trust browser-supplied profile fields.
- Email verification is required by default. Set SUPABASE_REQUIRE_EMAIL_VERIFICATION=false only for a deliberately configured development project.
- Django session cookies use Django's normal CSRF/session protections. Production must use HTTPS so Secure cookies are enabled.
- Do not use Supabase user_metadata for organization roles, staff status, ownership or authorization. Users can edit their own user metadata.
- Organization-level tenant isolation and role-based API permissions still need to be implemented before real customers or confidential tender documents are onboarded.
- The Django admin remains a separate privileged Django login surface. Link existing staff/superuser identities manually; never auto-link them by matching email.
- The free Redis Cloud endpoint is not TLS-enabled and should not carry confidential task payloads.

# Supabase Auth configuration

TenderPilot uses Supabase Auth for email/password authentication and keeps Django's existing User model as the application identity referenced by organizations, bids and audit records.

## Identity bridge
- The browser uses only SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY (or legacy anon key).
- The browser sends the Supabase access token to Django's /auth/session/ endpoint.
- Django validates the token against Supabase Auth and requires a confirmed email.
- SupabaseIdentity maps the Supabase UUID to the existing Django User row.
- Existing Django foreign keys remain unchanged. A matching email alone is never used to attach a new Supabase identity to an existing Django account.
- Django issues its own short-lived, HttpOnly, Secure-in-production session cookie. Authorization and workspace roles remain enforced by Django.

## Pilot onboarding
Set SUPABASE_REQUIRE_PILOT_INVITATION=true and populate SUPABASE_PILOT_OWNER_EMAILS with the first workspace owners. These users can provision their Django identity and create the initial workspace. Other new identities must have an active, unexpired invitation addressed to their verified email. Existing mapped identities continue to sign in.

## Supabase dashboard setup
1. Open Authentication → URL Configuration.
2. Set Site URL to the exact production HTTPS origin.
3. Add the production callback and password-reset URLs used by the frontend; do not use broad wildcard redirect patterns.
4. Enable email confirmations.
5. Configure SMTP and branded confirmation/recovery templates before inviting users.
6. Use the project's publishable key in the frontend environment. Never put the service-role key in browser code or the application image.

## Account-linking policy
Do not manually create SupabaseIdentity rows by matching email. Legacy Django users require a separate verified dual-auth account-linking process before they can use Supabase Auth. Preserve the original Django user primary key so Organization.owner, Bid.created_by and other foreign keys continue to reference the same account.

## Validation
Test a confirmed allowlisted owner, an invited user, an uninvited user, an unconfirmed email, an expired invitation, an email mismatch, a disabled Django account and a previously mapped identity whose Supabase email has changed. Confirm invalid tokens and Supabase outages fail closed.

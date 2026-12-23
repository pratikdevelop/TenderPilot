# TenderPilot

AI-assisted tender intelligence and bid management for Indian businesses.

## First release

TenderPilot's first release is an **invite-only pilot (v0.1.0)** for a small group of known organizations. It supports:

- Supabase Auth with verified identities bridged to Django's existing User model.
- Organization workspaces with owner, admin, member and viewer roles.
- Team invitations and organization-scoped bid workspaces.
- A curated shared tender catalogue with search and filtering.
- Bid decisions, stages, internal references and proposed amounts.
- Requirement checklists, reviewer assignment and owner/admin human verification.
- Private company evidence upload/download with workspace authorization.
- A paginated bid activity timeline recording key workflow events.

The tender catalogue must be populated and maintained through trusted operational processes. It is not yet an automated, comprehensive or real-time feed of all procurement sources. AI output is advisory only.

Use [the first-release checklist](docs/first-release-checklist.md) for go/no-go decisions, [the production deployment runbook](docs/production-deployment.md) for infrastructure setup, and [Supabase Auth setup](docs/supabase-auth.md) for identity configuration.

## Runtime and local development

TenderPilot uses Python 3.12 managed by uv. Your system Python is not changed.

    uv python install 3.12
    uv venv --python 3.12 .venv
    source .venv/bin/activate
    uv sync --active --all-groups --extra ai

## Services

- PostgreSQL: Supabase Session pooler. Configure POSTGRES_* values in .env.
- Authentication: Supabase Auth for registration, email confirmation, sign-in and password recovery. Django mirrors verified identities to its existing User model and keeps application ownership and permissions in Django. In production, new users are provisioned only for configured pilot-owner emails or emails with an active workspace invitation.
- Redis/Celery: Redis Cloud via REDIS_URL.
- AI: optional Groq integration via GROQ_API_KEY and GROQ_MODEL.

See [Supabase Auth setup](docs/supabase-auth.md) for identity configuration. Groq is optional; AI features remain advisory and require a configured API key.

## Run locally

Copy \`.env.example\` to \`.env\`, fill in the Supabase and Redis values, then run:

    python manage.py migrate
    python manage.py check
    pytest
    python manage.py runserver

Open /auth/signup/ to register and /auth/login/ to sign in. Local development allows self-registration by default; production requires an approved pilot-owner email or an active workspace invitation. The dashboard is at /dashboard/.

## Production

Production requires Python 3.12, PostgreSQL, verified Supabase Auth configuration, HTTPS, secure cookies, a private persistent media volume and a TLS-enabled Redis connection for worker workloads. Set SUPABASE_REQUIRE_PILOT_INVITATION=true and configure SUPABASE_PILOT_OWNER_EMAILS with the initial workspace-owner addresses. New users can only be provisioned when their email is on that list or has an active workspace invitation. The application blocks startup if required production security/authentication settings are unsafe or missing. Build the image with the committed Dockerfile so WhiteNoise's compressed static manifest is generated during the image build.

Run \`python manage.py check --deploy\` and apply migrations as a one-shot release job before starting web/worker containers. Follow the deployment runbook and go/no-go checklist.

## Boundaries of this pilot

This is not yet a public, fully automated tender SaaS. Automated nationwide tender ingestion/freshness, malware scanning and document extraction, a complete public API, AI-approved eligibility, billing, enterprise SSO, self-service data export/deletion and a contractual uptime SLA are not included. Company evidence uploads support PDF, PNG and JPEG with size/signature checks, but are not antivirus-scanned. Accept uploads only from known pilot users.

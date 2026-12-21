# TenderPilot

AI-assisted tender intelligence and bid management for Indian businesses.

## Runtime and local development

TenderPilot uses Python 3.12 managed by uv. Your system Python 3.8 is not changed.

    uv python install 3.12
    uv venv --python 3.12 .venv
    source .venv/bin/activate
    uv sync --active --all-groups --extra ai

## Services

- PostgreSQL: Supabase Session pooler. Configure POSTGRES_* values in .env.
- Authentication: Supabase Auth for registration, email confirmation, sign-in and password recovery. Django mirrors verified identities to its existing User model and keeps application ownership and permissions in Django.
- Redis/Celery: Redis Cloud via REDIS_URL.
- AI: Groq via GROQ_API_KEY and GROQ_MODEL.

See docs/supabase-groq-setup.md and docs/supabase-auth.md for setup instructions.

## Run locally

    python manage.py migrate
    python manage.py check
    python manage.py runserver

Open /auth/signup/ to register and /auth/login/ to sign in. The dashboard is at /dashboard/.

## Python 3.8 fallback

Python 3.8 fallback pins and end-of-life/security caveats are documented in compat/README.md. Groq and browser authentication integration target Python 3.12.

## Production and security status

The deployment branch includes Django production settings, Supabase PostgreSQL support, Redis Cloud configuration, health endpoints, CI and deployment documentation.

This remains a deployable foundation, not a complete tender SaaS product. Organization-level tenant isolation, customer-facing tender CRUD workflows, secure private file delivery, malware scanning, tender-source ingestion, AI extraction, audit logging and billing remain to be implemented and independently reviewed. Do not onboard customers or confidential tender documents until those controls are complete.

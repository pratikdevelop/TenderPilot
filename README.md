# TenderPilot

AI-assisted tender intelligence and bid management for Indian businesses.

## Runtime and local development

The supported development/production runtime is Python 3.12 managed by uv. Your system Python 3.8 is not changed.

```bash
uv python install 3.12
uv sync --all-groups --extra ai
cp .env.example .env
uv run python manage.py migrate
uv run python manage.py runserver
```

Windows PowerShell:

```powershell
uv python install 3.12
uv sync --all-groups --extra ai
Copy-Item .env.example .env
uv run python manage.py migrate
uv run python manage.py runserver
```

Python 3.8 fallback package markers and their end-of-life caveats are documented in `compat/README.md`. Do not deploy Python 3.8.

## Production baseline

The `deployment` branch includes a non-root Docker image, PostgreSQL/pgvector, password-protected Redis, one-shot migration service, persistent media volume, liveness/readiness checks, secure Django settings, CI, and a production runbook.

See [Production deployment runbook](docs/production-deployment.md).

## Run the stack locally with Docker Compose

Create a local `.env` with strong throwaway values and set at least:

```dotenv
DJANGO_SECRET_KEY=replace-with-a-long-random-local-secret
DJANGO_DEBUG=false
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1
DJANGO_CSRF_TRUSTED_ORIGINS=https://localhost
POSTGRES_DB=tenderpilot
POSTGRES_USER=tenderpilot
POSTGRES_PASSWORD=replace-with-a-local-db-password
POSTGRES_SSLMODE=disable
REDIS_PASSWORD=replace-with-a-local-redis-password
```

Then run:

```bash
docker compose config
docker compose up --build -d
docker compose ps
docker compose logs -f web worker
```

Put a TLS reverse proxy in front of the web service before any public exposure.

## Scope and security status

The current code provides organization, tender, document metadata, bid and compliance domain models, Django admin, and operational health endpoints. It is a hardened deployable foundation, **not yet a complete production SaaS**: tenant isolation, customer-facing CRUD workflows, secure private file delivery, malware scanning, tender-source ingestion, AI extraction, audit logging, and billing remain to be implemented and reviewed.

AI output must remain advisory. Humans must verify source clauses, eligibility decisions and all bid declarations. Do not automate legally binding bid submission.

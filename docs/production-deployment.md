# Production deployment runbook

TenderPilot's production target is Python 3.12, PostgreSQL 17 with pgvector, Redis 7, and a TLS-terminating reverse proxy. Python 3.8 is end-of-life and is not a supported production runtime.

## 1. Prepare secrets and environment

Copy `.env.example` to `.env` only for local development. For a real deployment, inject values from the hosting platform's secret manager. Never commit `.env`.

Required production values:

- `DJANGO_DEBUG=false`
- `DJANGO_SECRET_KEY`: unique high-entropy secret (at least 50 random characters)
- `DJANGO_ALLOWED_HOSTS`: exact hostnames, no scheme
- `DJANGO_CSRF_TRUSTED_ORIGINS`: exact HTTPS origins, including scheme
- `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`
- `REDIS_PASSWORD`
- `DB_ENGINE=postgresql`
- `POSTGRES_SSLMODE=require` when using managed PostgreSQL with TLS; for the private Compose network set `disable`
- `REDIS_URL` is composed internally by Compose from `REDIS_PASSWORD`

Use strong unique credentials. Do not use the example values in production.

## 2. Deploy with Compose

Install Docker Engine and the Compose plugin, then:

```bash
docker compose config
docker compose build --pull
docker compose up -d postgres redis
docker compose run --rm migrate
docker compose up -d web worker
docker compose ps
docker compose logs --tail=200 web worker
```

The web service is not published to the host. Place it behind a reverse proxy or managed ingress that terminates TLS and forwards `X-Forwarded-Proto: https`. Only expose HTTPS publicly. The proxy must preserve the Host header. Do not expose PostgreSQL or Redis publicly.

The Compose migration service is a one-shot job and must complete before web/worker start. For multi-replica or zero-downtime deployments, run migrations once as a release job, not independently in every web replica.

## 3. Health endpoints

- `GET /health/live/`: process liveness, no dependency checks.
- `GET /health/ready/`: readiness, including a PostgreSQL connection check.

Configure the platform load balancer to use readiness. Do not use liveness to restart the app for a transient database outage.

## 4. Static files and uploads

Static assets are collected into the image and served by WhiteNoise. User/tender uploads live on the persistent `media_data` volume in the sample Compose setup. For production scale, replace local media storage with a private S3-compatible bucket, enforce encryption and lifecycle policies, and serve downloads through authorization-checked, short-lived URLs. Never expose the media volume as a public web directory.

Before accepting untrusted tender files in a live environment, add antivirus/malware scanning, file-type and size allowlists, archive-bomb protections, private download authorization, retention/deletion rules, and audit logging. The current starter has not implemented those controls or a complete document-processing pipeline.

## 5. Operations

- Back up PostgreSQL with point-in-time recovery and regularly test restores.
- Back up uploaded media separately; verify database/media consistency.
- Set CPU/memory limits and monitor request latency, 5xx rate, worker health, database saturation, disk use, and queue depth.
- Rotate Django, database, Redis, and AI-provider credentials.
- Keep the reverse proxy, base image, Python packages, PostgreSQL and Redis patched.
- Use a separate staging environment and deploy immutable image tags, not `latest`.
- Run `python manage.py check --deploy` as part of release validation.
- Run migrations as an explicit release step with rollback/restore planning.

## 6. Current release limitations

This repository is a hardened deployable foundation, not a complete tender SaaS product. It currently has domain models and Django admin, but no customer-facing tender ingestion, complete REST CRUD/API authorization model, organization-level tenant isolation, secure upload/download workflow, AI extraction pipeline, billing, or operational audit trail. Do not onboard real customers or confidential tender documents until those product and security controls are implemented and independently reviewed.

# Production deployment runbook

TenderPilot's target runtime is Python 3.12, Supabase-hosted PostgreSQL with optional pgvector, Redis, and a TLS-terminating reverse proxy. Python 3.8 is end-of-life and is not a supported production runtime.

## 1. Database and secrets

For low-cost development and portfolio demos, Supabase Free can host the PostgreSQL database. In the Supabase dashboard, use **Connect -> Session pooler** for persistent Django processes on IPv4 networks. Copy the host, port, database, and username exactly as shown.

Required environment values:

- `DJANGO_DEBUG=false`
- `DJANGO_SECRET_KEY`: unique high-entropy secret (at least 50 random characters)
- `DJANGO_ALLOWED_HOSTS`: exact hostnames, no scheme
- `DJANGO_CSRF_TRUSTED_ORIGINS`: exact HTTPS origins, including scheme
- `DB_ENGINE=postgresql`
- `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT=5432`
- `POSTGRES_SSLMODE=require`
- `GROQ_API_KEY` and `GROQ_MODEL` when AI features are enabled
- `REDIS_URL`: Redis Cloud connection URL (or another managed Redis service)

Inject secrets through the hosting platform's secret manager. Never commit `.env`. Use a strong unique database password and rotate it if exposed.

For Supabase Free, enable the `vector` extension from Database -> Extensions if/when vector columns are introduced. The current starter does not yet use vector fields in its Django models.

## 2. Free-tier caveats

Supabase Free is useful for local development and demos, but it is not an always-on production guarantee: projects with low activity can be paused, database storage is limited, and automatic backups are not included. Before real customers depend on TenderPilot or confidential tender documents are stored, arrange a plan with appropriate availability, backups and recovery, and test restore procedures.

Groq free API limits depend on the account and model. Add bounded retries, rate-limit handling, usage monitoring and user-facing errors before enabling AI for multiple customers. Do not promise unlimited inference.

## 3. Deploy with Compose

The Compose file connects to Supabase using the `POSTGRES_*` values in `.env` and Redis Cloud using `REDIS_URL`; it does not run local PostgreSQL or Redis containers. The free Redis Cloud tier has no TLS and is not suitable for confidential production workloads. Use a TLS-enabled managed Redis plan/service for production and configure `rediss://`.

```bash
docker compose config
docker compose build --pull
docker compose run --rm migrate
docker compose up -d web worker
docker compose ps
docker compose logs --tail=200 web worker
```

The web service is not published to the host. Place it behind a reverse proxy or managed ingress that terminates TLS and forwards `X-Forwarded-Proto: https`. Only expose HTTPS publicly. The proxy must preserve the Host header. Do not expose Redis or the database publicly.

The migration service is a one-shot job and must complete before web/worker start. For multi-replica or zero-downtime deployments, run migrations once as a release job, not independently in every web replica.

## 4. Health endpoints

- `GET /health/live/`: process liveness, no dependency checks.
- `GET /health/ready/`: readiness, including a PostgreSQL connection check.

Configure the platform load balancer to use readiness. Do not use liveness to restart the app for a transient database outage.

## 5. Static files and uploads

Static assets are collected into the image and served by WhiteNoise. User/tender uploads live on the persistent `media_data` volume in the sample Compose setup. For production scale, replace local media storage with a private S3-compatible bucket, enforce encryption and lifecycle policies, and serve downloads through authorization-checked, short-lived URLs. Never expose the media volume as a public web directory.

Before accepting untrusted tender files in a live environment, add antivirus/malware scanning, file-type and size allowlists, archive-bomb protections, private download authorization, retention/deletion rules, and audit logging. The current starter has not implemented those controls or a complete document-processing pipeline.

## 6. Operations

- Back up PostgreSQL and regularly test restores; Supabase Free does not include automatic backups.
- Back up uploaded media separately; verify database/media consistency.
- Set CPU/memory limits and monitor request latency, 5xx rate, worker health, database saturation, disk use, and queue depth.
- Rotate Django, database, Redis, and Groq credentials.
- Keep the reverse proxy, base image, Python packages, PostgreSQL and Redis patched.
- Use a separate staging environment and deploy immutable image tags, not `latest`.
- Run `python manage.py check --deploy` as part of release validation.
- Run migrations as an explicit release step with rollback/restore planning.

## 7. Current release limitations

This repository is a hardened deployable foundation, not a complete tender SaaS product. It currently has domain models and Django admin, but no customer-facing tender ingestion, complete REST CRUD/API authorization model, organization-level tenant isolation, secure upload/download workflow, AI extraction pipeline, billing, or operational audit trail. Do not onboard real customers or confidential tender documents until those product and security controls are implemented and independently reviewed.

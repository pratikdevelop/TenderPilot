# Production deployment runbook

This runbook describes the supported TenderPilot first-release deployment: an invite-only pilot for curated tender discovery, organization workspaces, bid tracking, compliance checklists, reviewer assignments, evidence documents and an activity timeline.

It is not a public launch approval by itself. Complete \`docs/first-release-checklist.md\` and obtain a go/no-go from the release owner before inviting external organizations.

## 1. Supported runtime

- Python 3.12 (the Python 3.8 compatibility job is not a supported production runtime).
- Django and Gunicorn in the web container.
- Supabase-hosted PostgreSQL using the Session pooler.
- Supabase Auth for account registration, verification, login and password recovery.
- Redis Cloud or another managed Redis service for the Celery worker.
- A TLS-terminating reverse proxy or managed HTTPS ingress.
- Persistent private media storage shared by the web and worker containers.

## 2. Production environment

Set these values in the hosting platform's secret/environment manager. Do not commit a production \`.env\`.

| Variable | Requirement |
|---|---|
| \`DJANGO_DEBUG\` | \`false\` |
| \`DJANGO_SECRET_KEY\` | Unique random value, at least 50 characters |
| \`DJANGO_ALLOWED_HOSTS\` | Exact hostnames only; no scheme or wildcard |
| \`DJANGO_CSRF_TRUSTED_ORIGINS\` | Exact HTTPS site origin(s), including scheme |
| \`DJANGO_SECURE_SSL_REDIRECT\` | \`true\` |
| \`DJANGO_HSTS_SECONDS\` | 31536000 after HTTPS is confirmed |
| \`DJANGO_HSTS_INCLUDE_SUBDOMAINS\` | \`false\` unless every subdomain is HTTPS-ready |
| \`DJANGO_HSTS_PRELOAD\` | Keep \`false\` until the domain owner deliberately submits the domain for preload |
| \`DB_ENGINE\` | \`postgresql\` |
| \`POSTGRES_DB/USER/PASSWORD/HOST/PORT\` | Exact Supabase Session pooler values; port normally 5432 |
| \`POSTGRES_SSLMODE\` | \`require\` |
| \`SUPABASE_URL\` | Project HTTPS URL |
| \`SUPABASE_PUBLISHABLE_KEY\` | Publishable key or legacy anon key; never \`sb_secret_\` or \`service_role\` |
| \`SUPABASE_REQUIRE_EMAIL_VERIFICATION\` | \`true\` |
| \`SUPABASE_REQUIRE_PILOT_INVITATION\` | \`true\` |
| \`SUPABASE_PILOT_OWNER_EMAILS\` | Comma-separated approved initial workspace-owner email addresses |
| \`SUPABASE_AUTH_TIMEOUT\` | 1–30 seconds |
| \`SUPABASE_DJANGO_SESSION_AGE\` | 600–86400 seconds; default 3300 |
| \`REDIS_URL\` | Prefer \`rediss://\` with TLS for any non-local environment |
| SMTP variables | Configure a verified sender and provider credentials before relying on email invitations |
| \`GROQ_API_KEY\` | Optional; AI-assisted operations must remain advisory and human-reviewed |

TenderPilot now fails at startup when required production host, secret, HTTPS, CSRF, Supabase Auth or pilot-access settings are unsafe or missing. The first-release gate provisions a new Django user only for a verified email in \`SUPABASE_PILOT_OWNER_EMAILS\` or one with a non-expired, unused workspace invitation. Existing Supabase identity mappings continue to work. Create the workspace invitation before the invitee signs up, and require the invitee to use the same email address. This keeps application access invite-only without requiring an operator to manually link existing Django users by email. Run the Django production check during release as a second validation.

Supabase Auth may keep email/password registration enabled so an invited person can create an Auth identity, but an uninvited identity cannot establish a TenderPilot/Django session. Configure the initial workspace-owner emails in the server-side allowlist; do not place this list or any service-role key in browser settings. In pilot mode, only those bootstrap-owner addresses can create new workspaces; invited members and viewers can only access the workspace(s) to which they have been granted membership.

For Supabase Auth, configure the production Site URL and exact redirect allow-list entries for \`https://YOUR_DOMAIN/auth/callback/\` and \`https://YOUR_DOMAIN/auth/reset-password/\`. Keep email confirmation enabled. See \`docs/supabase-auth.md\`.

## 3. Database and release migrations

Use a separate Supabase project for staging and production. Use a production database role with only the permissions required by the application and keep connection credentials in the secret manager.

Before deploying a migration:
1. Take a database backup/export and confirm the restore procedure is known.
2. Deploy an immutable application image.
3. Run \`python manage.py check --deploy\`.
4. Run \`python manage.py migrate --plan\` and review the plan.
5. Run the one-shot migration job: \`python manage.py migrate --noinput\`.
6. Start web and worker services only after the migration job succeeds.
7. Smoke-test login, dashboard, workspace access and the health endpoints.

The reviewer assignment migration adds nullable assignment fields; the bid activity migration creates a new activity table. They are additive. Do not reset, fake, reverse or manually edit migration history to resolve deployment problems. Back up and diagnose the actual schema first.

## 4. Deploy with Compose

The sample Compose file connects to hosted PostgreSQL and Redis; it does not run local database or Redis containers.

\`\`\`bash
docker compose config
docker compose build --pull
docker compose run --rm migrate
docker compose up -d --no-deps web worker
docker compose ps
docker compose logs --tail=200 web worker
\`\`\`

The \`web\` service is not published to the host. Put it behind a reverse proxy or managed ingress that:
- terminates TLS and redirects HTTP to HTTPS;
- forwards the original Host header;
- sets \`X-Forwarded-Proto: https\` and overwrites any client-supplied value;
- does not expose the application port, Redis, PostgreSQL or the media volume publicly.

Run migrations once as a release job. Do not run migrations independently in every web replica.

## 5. Health checks

- \`GET /health/live/\`: process liveness only.
- \`GET /health/ready/\`: readiness including a database connection check.

Use readiness for load-balancer routing and liveness for process restart decisions. A temporary database outage should not cause liveness restarts.

## 6. Evidence documents and storage boundary

The first release supports owner/admin uploads of PDF, PNG and JPEG company evidence up to 10 MB. Documents are stored on the persistent private \`media_data\` volume and streamed only through a workspace-membership-checked Django download view. Do not expose \`MEDIA_ROOT\` through the reverse proxy, object-store public access, or a static file server.

The current upload checks extension, size and basic file signature. It does **not** provide antivirus scanning, content disarm/reconstruction, OCR/extraction validation, or an automated retention/deletion workflow. For the initial pilot, accept documents only from known users and provide upload guidance. Do not invite anonymous public uploads or claim malware scanning is available.

Back up media separately from PostgreSQL and test a restore of both. For a later multi-tenant commercial launch, move to private object storage with encryption, lifecycle controls, malware scanning, short-lived authorized downloads and documented retention/deletion behavior.

## 7. Email, Redis and AI

- Confirm SMTP delivery for invitation, confirmation and password recovery flows. Test spam placement and sender-domain authentication. The UI supports a manual invitation-link fallback, but it should not be the primary customer onboarding path.
- Use TLS-enabled Redis for production workloads. Do not put confidential bid content into an unencrypted free-tier Redis service.
- Groq is optional. Do not enable user-facing AI decisions until request limits, timeout behavior, retry policy, usage controls and human review are validated. AI output must never approve a bid or compliance requirement automatically.

## 8. Monitoring, backup and incident readiness

Monitor web 5xx rate, response latency, worker health, queue depth, database saturation, disk/media usage, memory and external Supabase/Redis/Groq errors. Keep application logs on stdout/stderr and avoid logging access tokens, passwords, invitation tokens, document contents or internal bid note contents.

- Configure PostgreSQL backups appropriate to the data classification and test restores on a schedule.
- Back up uploaded media and test restoring media together with database records.
- Set alerts for failed health checks, elevated 5xx rates, database/Redis connection failures and disk thresholds.
- Document who can access production data, rotate secrets, respond to incidents and approve releases.
- Use immutable image tags and retain the previous known-good image for rollback.
- Before rollback after a schema migration, verify backward compatibility; prefer a forward fix if the new schema is not compatible with the old image.

## 9. First-release product boundaries

The first release is a controlled pilot, not a fully automated tender marketplace. It includes:
- Supabase Auth bridged to the existing Django User model;
- workspace ownership, roles, invitations and organization-scoped bid records;
- a shared tender catalogue whose records must be curated/loaded through trusted administrative or operational processes;
- bid decisions and pipeline tracking;
- requirement checklists, reviewer assignment and human verification;
- private company evidence upload/download and a bid activity timeline.

It does not yet include:
- an automated, production-grade tender-source ingestion and freshness pipeline;
- a complete public customer API or integration platform;
- a malware-scanning/document extraction pipeline;
- automatic eligibility decisions or AI-approved submissions;
- subscription billing, metering, enterprise SSO or a contractual SLA;
- a full compliance/privacy portal or self-service data export/deletion workflow.

Do not market these absent capabilities as available. Keep the first release invite-only while validating workflow fit, support load and data-handling procedures.

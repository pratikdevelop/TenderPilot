# Production deployment runbook

## Recommended pilot topology: Render

The repository includes a Render Blueprint in `render.yaml`. It creates one Docker-based web service in Render's Singapore region, deploys from the `deployment` branch after GitHub Actions checks pass, runs Django migrations as a pre-deploy command, and mounts a private persistent disk at `/app/media`.

The Blueprint intentionally keeps PostgreSQL and authentication on Supabase. It does not create a second database or a Redis service. No Celery task definitions currently exist in the application, so the v0.1.0 pilot does not need an always-running worker. Add a worker and Redis only when background tasks are introduced.

The configured `0.5c-512mb` web plan is a paid Render plan. A paid web service is required for both the persistent media disk and the pre-deploy migration command. Render's persistent disk also means deploys are not zero-downtime; schedule pilot deployments during a quiet period. If uninterrupted deploys or multiple app instances become necessary, move company evidence to private object storage before scaling.

## Create the Render Blueprint

1. Push the release branch to GitHub and confirm the latest GitHub Actions run is green.
2. In the Render Dashboard, choose **New → Blueprint Instance** and connect `pratikdevelop/TenderPilot`.
3. Select the `deployment` branch and the root `render.yaml` Blueprint.
4. Review the proposed `tenderpilot-web` service. Keep the Singapore region and paid `0.5c-512mb` plan for this single-instance pilot.
5. Supply the prompted environment variables described below. Render generates `DJANGO_SECRET_KEY` automatically and obtains the initial Render hostname/origin from the service itself.
6. Apply the Blueprint and watch the build, pre-deploy migration, and first health check in Render.

Do not create a Render Postgres database for this Blueprint. The service is configured to use the existing Supabase PostgreSQL database.

## Required Render environment values

The Blueprint prompts for these values. Use the Supabase project's **Session pooler** connection details (TLS enabled). It also prompts for the server-side Groq API key so the AI Tender Brief can be enabled:

- `POSTGRES_DB`: usually `postgres`.
- `POSTGRES_USER`: the Supabase pooler username, commonly `postgres.<project-ref>`.
- `POSTGRES_PASSWORD`: the database password for that Supabase project.
- `POSTGRES_HOST`: the Supabase Session pooler hostname.
- `SUPABASE_URL`: the project URL, for example `https://<project-ref>.supabase.co`.
- `SUPABASE_PUBLISHABLE_KEY`: the publishable key (or legacy anon key); never use a service-role/secret key.
- `SUPABASE_PILOT_OWNER_EMAILS`: comma-separated verified email addresses permitted to create the initial pilot workspaces.
- `GROQ_API_KEY`: server-side Groq API key; the Blueprint stores it as a secret and never exposes it to browser code.

The Blueprint sets production mode, email verification, invitation-only provisioning, TLS for PostgreSQL, secure cookies, and HTTPS redirects. It generates a strong Django secret. `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS` are wired to Render's generated service hostname and URL. If you add a custom domain later, add that hostname to `DJANGO_ALLOWED_HOSTS` and its HTTPS origin to `DJANGO_CSRF_TRUSTED_ORIGINS` in the Render Dashboard.

Optional settings can be added in the Render service's Environment tab:

- SMTP delivery: `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `EMAIL_USE_SSL`, and `DEFAULT_FROM_EMAIL`. Test delivery to real pilot mailboxes. Until SMTP is configured, use the application's invitation-link fallback.
- AI assistance: `GROQ_API_KEY` is prompted by the Blueprint and stored in Render's secret environment; `GROQ_MODEL` defaults to `openai/gpt-oss-20b`. The AI Tender Brief reads text-based tender PDFs and only the company evidence PDFs the user selects after consent. AI requests run synchronously in the web request in this pilot; monitor request latency and upgrade to a background worker/queue before higher-volume use.
- Redis/Celery: set `REDIS_URL` to a TLS-enabled Redis URL only when the application introduces background tasks and a Render worker service.

Never commit secrets or paste credentials into GitHub issues, commit messages, or logs.

## Supabase dashboard

1. Enable email confirmation.
2. Set the Supabase Site URL to the deployed Render URL.
3. Add the exact Render URL and the application's login/callback/password-recovery URLs to the allowed redirect URLs. Keep the list restricted to the production host.
4. Configure SMTP/custom email delivery in Supabase Auth if using Supabase's confirmation and recovery emails.
5. Verify the project URL and publishable key against the Render service environment.

## Release and deployment behavior

1. Render builds the committed Dockerfile. The image generates the WhiteNoise compressed static manifest during the build.
2. Render runs `python manage.py migrate --noinput` in the web service's pre-deploy step. Do not also run migrations from the Gunicorn start command or concurrently from another service.
3. Render starts Gunicorn on the assigned `PORT` and checks `/health/ready/` before routing traffic.
4. Confirm `/health/live/` and `/health/ready/` return success, then confirm login, CSS, JavaScript, and the Django admin load without missing static assets.
5. When AI is enabled, run one report using a representative tender PDF and selected test company evidence; verify page quotes, redaction, consent, report isolation and no automatic verification.
6. Complete the smoke test below before inviting the pilot cohort.

For a self-hosted single-machine deployment, `compose.yaml` remains available. Run the release-profile migration service once before starting the web service; its media volume is private and persistent.

## Private evidence storage

The Render Blueprint attaches a private persistent disk at `/app/media`, matching Django's `MEDIA_ROOT`. Do not expose this directory through a public media route, static host, or CDN. File downloads must continue to use the authenticated Django workspace-scoped view.

Render persistent disks are attached to one service and do not provide a shared filesystem between separate web/worker services. This pilot therefore keeps uploads and downloads on the web service. Before moving file processing to a worker or running multiple app instances, implement private object storage with authenticated access. Back up evidence files separately from PostgreSQL and test restore; a disk snapshot alone is not a complete application backup.

## Smoke test

- Sign in as the allowlisted pilot owner and create a workspace.
- Invite a second verified email as a member and a third as a viewer.
- Accept each invitation; confirm role-specific UI and server-side permissions.
- Add a curated tender, open it in the workspace and start a bid.
- Update a bid decision and status; verify activity history.
- Add a requirement, assign a reviewer, attach company evidence, download it as an authorized user and verify a non-member cannot download it.
- Verify/reopen a compliance item as owner/admin; confirm ordinary members cannot verify.
- Sign out and back in; test password recovery and expired/invalid sessions.
- Confirm database readiness, invitation email delivery (or invitation-link fallback), static assets, and logs.

## Rollback

Keep the previous Render deploy available. For application-only rollback, redeploy the previous image if its schema remains compatible. Do not automatically reverse migrations: database rollback must be planned per migration and backed by a verified backup. If a migration is not backward-compatible, use a forward fix or restore a tested backup during a controlled maintenance window.

## Operational limits

This pilot has no contractual uptime SLA, automated nationwide tender ingestion, malware scanning, public self-service signup, billing or enterprise SSO. The tender catalogue is manually curated. A single Render web instance and its attached disk are used for the pilot; scale-out requires a private object-storage migration first.

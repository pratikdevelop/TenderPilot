# Production deployment runbook

## Deployment model
The image runs Django/Gunicorn and a Celery worker. PostgreSQL and Redis are managed external services. Company evidence must use private persistent storage. The Docker Compose file is a reference for a single-host pilot; use your hosting provider's equivalent persistent volume and release-job features if deploying elsewhere.

## Required environment
Set secrets in the hosting provider's secret manager, not in Git:
- DJANGO_SECRET_KEY: unique random value, at least 50 characters.
- DJANGO_DEBUG=false.
- DJANGO_ALLOWED_HOSTS: exact hostnames, comma-separated, no wildcard.
- DJANGO_CSRF_TRUSTED_ORIGINS: exact HTTPS origin(s), including scheme.
- DJANGO_SECURE_SSL_REDIRECT=true.
- SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY: project URL and publishable/anon key only.
- SUPABASE_REQUIRE_EMAIL_VERIFICATION=true.
- SUPABASE_REQUIRE_PILOT_INVITATION=true.
- SUPABASE_PILOT_OWNER_EMAILS: comma-separated normalized initial owner emails.
- POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_HOST, POSTGRES_PORT=5432, POSTGRES_SSLMODE=require.
- REDIS_URL: TLS URL beginning rediss://.
- SMTP: EMAIL_HOST, EMAIL_PORT, EMAIL_HOST_USER, EMAIL_HOST_PASSWORD, EMAIL_USE_TLS, DEFAULT_FROM_EMAIL.
- Optional GROQ_API_KEY and GROQ_MODEL.

Do not set a Supabase service-role/secret key in the browser or application image. Never commit a populated .env.

## Supabase dashboard
1. Enable email confirmation.
2. Set the production Site URL and exact allowed redirect URLs for login, callback, password reset and recovery.
3. Configure SMTP/custom email delivery before inviting users.
4. Verify the project URL and publishable key against production environment values.
5. Keep database access on TLS and restrict database credentials to the application.

## Build and release
1. Build the image from the exact release commit. The Dockerfile runs collectstatic at build time to generate WhiteNoise's compressed manifest.
2. Run python manage.py check --deploy with the real production environment.
3. Run python manage.py migrate --noinput once as a release job. Do not run migrations concurrently from multiple web/worker replicas.
4. Start web and worker processes.
5. Confirm /health/live/ returns 200 and /health/ready/ returns 200.
6. Confirm static CSS/JS assets return 200 and the browser console has no missing manifest assets.
7. Complete the smoke test before inviting the pilot cohort.

## Private media requirement
The default Django FileSystemStorage stores uploads under MEDIA_ROOT. Mount a persistent private volume at that path for a single-host deployment, shared by web and worker if workers process files. Do not expose MEDIA_ROOT through a public web server or CDN. For multi-host deployments, implement a private object-storage backend with authenticated access before scaling beyond one host. Back up evidence files separately from the database and test restore.

## Smoke test
- Sign in as the allowlisted pilot owner and create a workspace.
- Invite a second verified email as a member and a third as a viewer.
- Accept each invitation; confirm role-specific UI and server-side permissions.
- Add a curated tender, open it in the workspace and start a bid.
- Update a bid decision and status; verify activity history.
- Add a requirement, assign a reviewer, attach company evidence, download it as an authorized user and verify a non-member cannot download it.
- Verify/reopen a compliance item as owner/admin; confirm ordinary members cannot verify.
- Sign out and back in; test password recovery and expired/invalid sessions.
- Confirm database readiness, worker startup, invitation email and logs.

## Rollback
Keep the previous image available. For application-only rollback, redeploy the previous image if its schema remains compatible. Do not automatically reverse migrations: database rollback must be planned per migration and backed by a verified backup. If a migration is not backward-compatible, use a forward fix or restore a tested backup during a controlled maintenance window.

## Operational limits
This pilot has no contractual uptime SLA, automated nationwide tender ingestion, malware scanning, public self-service signup, billing or enterprise SSO. Operators must curate tender data and accept evidence uploads only from known pilot users.

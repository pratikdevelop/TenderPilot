# TenderPilot

AI-assisted tender intelligence and bid management for Indian businesses.

## Runtime and local development

TenderPilot uses **Python 3.12 managed by uv**. Your system Python 3.8 is not changed.

### Linux / macOS

From the repository root, on the \`deployment\` branch:

\`\`\`bash
uv python install 3.12
uv venv --python 3.12 .venv
source .venv/bin/activate
uv sync --active --all-groups --extra ai
\`\`\`

### Windows PowerShell

\`\`\`powershell
uv python install 3.12
uv venv --python 3.12 .venv
.\\.venv\\Scripts\\Activate.ps1
uv sync --active --all-groups --extra ai
\`\`\`

## Supabase PostgreSQL + Groq

TenderPilot can use Supabase-hosted PostgreSQL instead of running a local PostgreSQL server. See [Supabase + Groq setup](docs/supabase-groq-setup.md).

Supabase Auth is integrated with the existing Django user model through a separate identity mapping. Open **/auth/** for the Django-served sign-in page; the API accepts Supabase access tokens at **/api/auth/me/**. See the authentication section in the setup guide before enabling it.

- Supabase connection: use the **Session pooler** connection values from Dashboard -> Connect. Set SSL mode to \`require\`.
- AI provider: Groq's official Python SDK. Configure \`GROQ_API_KEY\` and \`GROQ_MODEL\` in \`.env\`.
- Redis: run locally with \`docker compose up -d redis\` while developing on the host, or use the Compose Redis service for the containerized stack.

Keep SQLite as the default in \`.env\` until your Supabase credentials are filled in. Never commit \`.env\` or API keys.

## Python 3.8 fallback

Python 3.8 fallback pins and their end-of-life/security caveats are documented in \`compat/README.md\`. The current Groq SDK requires Python 3.10+, so the \`ai\` extra is intentionally unavailable in the Python 3.8 compatibility profile. Use Python 3.12 for AI development and deployment.

## Production baseline

The \`deployment\` branch includes Django production settings, PostgreSQL support, password-protected Redis, a migration service, persistent media storage, health endpoints, CI and deployment documentation.

## Scope and security status

The current code provides organization, tender, document metadata, bid and compliance domain models, Django admin, operational health endpoints and a reusable Groq client wrapper. It is a deployable foundation, **not yet a complete production SaaS**: tenant isolation, customer-facing CRUD workflows, secure private file delivery, malware scanning, tender-source ingestion, AI extraction, audit logging and billing remain to be implemented and reviewed.

The Supabase Free plan is suitable for development and a portfolio demo, not a production availability guarantee. Do not store confidential bid documents until authorization, private storage, malware scanning, backups and tenant isolation are implemented and reviewed.

AI output must remain advisory. Humans must verify source clauses, eligibility decisions and all bid declarations. Do not automate legally binding bid submission.

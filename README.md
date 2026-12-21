# TenderPilot

AI-assisted tender intelligence and bid management for Indian businesses.

## Runtime and local development

TenderPilot uses **Python 3.12 managed by uv**. Your system Python 3.8 is not changed. The repository does not pin uv to a specific minor release; current uv releases such as 0.13.9 are allowed.

### Linux / macOS

From the repository root, on the `deployment` branch:

```bash
# Install managed Python (you have already done this if it says 3.12.16 installed)
uv python install 3.12

# Create the project virtual environment explicitly
uv venv --python 3.12 .venv

# Activate it
source .venv/bin/activate

# Install project, development, and optional AI dependencies into .venv
uv sync --active --all-groups --extra ai

# Create your local environment file
cp .env.example .env

# Initialize the database and start Django
uv run --active python manage.py migrate
uv run --active python manage.py runserver
```

### Windows PowerShell

```powershell
uv python install 3.12
uv venv --python 3.12 .venv
.\.venv\Scripts\Activate.ps1
uv sync --active --all-groups --extra ai
Copy-Item .env.example .env
uv run --active python manage.py migrate
uv run --active python manage.py runserver
```

You can also run `uv sync --all-groups --extra ai` without manually creating the environment; uv automatically creates `.venv` using `.python-version`. The explicit steps above are provided because some developers prefer to create and activate the virtual environment first.

### Python 3.8 fallback

Python 3.8 fallback pins and their end-of-life/security caveats are documented in `compat/README.md`. This mode is for compatibility testing only; do not deploy Python 3.8.

## Production baseline

The `deployment` branch includes a non-root Docker image, PostgreSQL/pgvector, password-protected Redis, one-shot migration service, persistent media volume, liveness/readiness checks, secure Django settings, CI, and a production runbook.

See [Production deployment runbook](docs/production-deployment.md).

## Scope and security status

The current code provides organization, tender, document metadata, bid and compliance domain models, Django admin, and operational health endpoints. It is a hardened deployable foundation, **not yet a complete production SaaS**: tenant isolation, customer-facing CRUD workflows, secure private file delivery, malware scanning, tender-source ingestion, AI extraction, audit logging, and billing remain to be implemented and reviewed.

AI output must remain advisory. Humans must verify source clauses, eligibility decisions and all bid declarations. Do not automate legally binding bid submission.

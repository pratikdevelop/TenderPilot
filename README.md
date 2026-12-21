# TenderPilot

AI-assisted tender intelligence and bid management for Indian businesses.

This repository contains the Django starter application, managed by **uv**. The recommended path uses uv-managed Python 3.12, so a laptop's system Python 3.8 remains unchanged. A legacy Python 3.8 dependency profile is also documented for local compatibility testing only.

## Quick start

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

See `compat/README.md` and `docs/dependency-matrix.md` for Python 3.8 fallback pins and support caveats.

## Project status

Starter foundation only: organizations, company documents, tenders, requirements, bids, compliance items, admin, health endpoint, API schema/docs, Docker Compose for PostgreSQL/pgvector and Redis, and CI configuration.

Tender-source ingestion, verified eligibility evaluation, AI extraction, document workflows and bid collaboration are planned follow-up phases. AI-generated text is always a draft; people must verify claims and approve submissions.

## Safety and security

Never commit secrets or actual company/tender documents. Treat tender documents as untrusted input. Do not automate bid submission or make binding declarations on behalf of a company.

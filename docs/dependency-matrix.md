# Dependency versions (checked 21 December 2026)

| Component | Modern/default | Python 3.8 fallback |
|---|---:|---:|
| Python runtime | uv-managed CPython 3.12 | uv-managed CPython 3.8 (legacy test only) |
| Django | 5.2.20 LTS | 4.2.30 (security support ended 2026-04-07) |
| Django REST Framework | 3.18.3 | 3.15.2 |
| django-filter | 26.2 | 24.3 |
| Celery | 5.7.0 | 5.5.3 |
| Psycopg | 3.3.10 | 3.2.13 |
| pgvector | 0.5.1 | 0.3.6 |
| pypdf | 7.4.2 | 5.9.0 |
| django-cors-headers | 4.9.0 | Not installed; use same-origin requests |

Why Django 5.2 LTS instead of Django 6.1.4? Django 6.1.4 is the latest feature release, but 5.2 is the LTS branch and has a longer security-support window. The project targets a live business workflow, so the default favors LTS stability. Upgrade to Django 6.1 only after verifying all Django extensions and running the test matrix.

The constraints are encoded in PEP 508 markers in `pyproject.toml`. The initial `uv sync` resolves the full dependency graph and creates `uv.lock`; commit that file to freeze transitive dependencies. Package metadata and support information change over time, so re-check before upgrading.

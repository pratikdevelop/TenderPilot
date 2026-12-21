# Python 3.8 compatibility profile (legacy only)

The main \`pyproject.toml\` supports Python >=3.8 and uses PEP 508 environment markers to select compatible package lines. Run the profile with:

\`\`\`bash
uv python install 3.8
uv sync --python 3.8 --all-groups
uv run --python 3.8 python manage.py check
\`\`\`

## Important security warning

Python 3.8 is end-of-life. Django 4.2.30 is the latest patch shown for that line, but Django 4.2 extended security support ended **7 April 2026**. This profile is for local compatibility/testing only. Use the default uv-managed Python 3.12 runtime for development that will be deployed and for production.

## Key fallback pins on Python 3.8

| Package | Modern/default line | Python 3.8 fallback | Reason |
|---|---:|---:|---|
| Django | 5.2.20 LTS | 4.2.30 | Django 5.x needs Python 3.10+; 4.2 is the last Django line supporting 3.8. |
| Django REST Framework | 3.18.3 | 3.15.2 | Current DRF requires Python 3.10+. |
| django-filter | 26.2 | 24.3 | Current releases require Python 3.11+. |
| Celery | 5.7.0 | 5.5.3 | Celery 5.7 requires Python 3.11+. |
| psycopg[binary] | 3.3.10 | 3.2.13 | Current Psycopg 3.3 line dropped Python 3.8. |
| pgvector | 0.5.1 | 0.3.6 | Current pgvector package requires Python 3.10+. |
| pypdf | 7.4.2 | 5.9.0 | Current pypdf requires Python 3.10+. |
| django-cors-headers | 4.9.0 | Not installed | Current release requires Python 3.9+; use same-origin requests for the legacy profile. |
| Groq SDK | 1.7.0 | Not installed | Current official SDK requires Python 3.10+; AI integration is supported on the project's Python 3.12 runtime. |

The exact markers and pins live in \`pyproject.toml\`; \`uv.lock\` captures the resolved transitive graph. If a later patch is published for one of the legacy lines, review its \`Requires-Python\`, Django compatibility, and security status before updating it.

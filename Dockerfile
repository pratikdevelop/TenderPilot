# Multi-stage image: uv is copied from its official image; runtime is non-root.
FROM ghcr.io/astral-sh/uv:0.13.9 AS uv
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_PREFERENCE=system \
    PATH="/opt/venv/bin:$PATH"

COPY --from=uv /uv /uvx /bin/
WORKDIR /app

RUN apt-get update \
    && apt-get install --no-install-recommends -y gosu \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 10001 tenderpilot \
    && useradd --system --uid 10001 --gid tenderpilot --home-dir /app tenderpilot

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --python /usr/local/bin/python --locked --no-dev --no-install-project --extra ai

COPY --chown=tenderpilot:tenderpilot . .
COPY --chown=root:root docker-entrypoint.sh /usr/local/bin/docker-entrypoint

# Generate the production WhiteNoise manifest during image build.
# These temporary values are build-only; runtime secrets are supplied at deployment.
RUN DJANGO_DEBUG=false \
    DJANGO_SECRET_KEY=build-only-secret-key-not-used-at-runtime-12345678901234567890 \
    DJANGO_ALLOWED_HOSTS=localhost \
    DJANGO_CSRF_TRUSTED_ORIGINS=https://localhost \
    SUPABASE_URL=https://build-placeholder.supabase.co \
    SUPABASE_PUBLISHABLE_KEY=sb_publishable_build_placeholder \
    SUPABASE_REQUIRE_EMAIL_VERIFICATION=true \
    SUPABASE_REQUIRE_PILOT_INVITATION=true \
    SUPABASE_PILOT_OWNER_EMAILS=build-owner@example.com \
    DB_ENGINE=postgresql POSTGRES_DB=build POSTGRES_USER=build \
    POSTGRES_PASSWORD=build POSTGRES_HOST=127.0.0.1 POSTGRES_SSLMODE=disable \
    python manage.py collectstatic --noinput

RUN mkdir -p /app/media \
    && chown -R tenderpilot:tenderpilot /app /opt/venv \
    && chmod 0755 /usr/local/bin/docker-entrypoint

# Render mounts its persistent disk after image creation. Fix mount ownership,
# then drop privileges before executing Gunicorn or a one-off release command.
USER root
ENTRYPOINT ["/usr/local/bin/docker-entrypoint"]
# Render's default web-service port. Local Compose overrides PORT to 8000.
EXPOSE 10000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.getenv('PORT', '10000') + '/health/live/', timeout=3)" || exit 1

# Honor Render's assigned PORT while retaining a useful default for Docker runs.
CMD ["sh", "-c", "exec gunicorn config.wsgi:application --bind=0.0.0.0:${PORT:-10000} --workers=${WEB_CONCURRENCY:-1} --threads=2 --timeout=90 --graceful-timeout=30 --max-requests=1000 --max-requests-jitter=100 --access-logfile=- --error-logfile=-"]

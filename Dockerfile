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

RUN groupadd --system --gid 10001 tenderpilot \
    && useradd --system --uid 10001 --gid tenderpilot --home-dir /app tenderpilot

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --python /usr/local/bin/python --locked --no-dev --no-install-project --extra ai

COPY --chown=tenderpilot:tenderpilot . .
RUN mkdir -p /app/staticfiles /app/media \
    && chown -R tenderpilot:tenderpilot /app /opt/venv

USER tenderpilot
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/live/', timeout=3)" || exit 1

CMD ["gunicorn", "config.wsgi:application", "--bind=0.0.0.0:8000", "--workers=3", "--threads=2", "--timeout=60", "--graceful-timeout=30", "--max-requests=1000", "--max-requests-jitter=100", "--access-logfile=-", "--error-logfile=-"]

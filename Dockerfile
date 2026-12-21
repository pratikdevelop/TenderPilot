# Production container uses a maintained, project-local Python runtime.
FROM ghcr.io/astral-sh/uv:0.10.0 AS uv
FROM python:3.12-slim

COPY --from=uv /uv /uvx /bin/
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

COPY pyproject.toml .python-version README.md ./
RUN UV_PYTHON_PREFERENCE=system uv lock \
    && UV_PYTHON_PREFERENCE=system uv sync --frozen --python /usr/local/bin/python --no-dev --no-install-project
COPY . .

ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000
CMD ["uv", "run", "--no-sync", "gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000"]

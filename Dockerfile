# One image for the web service (and the worker, if you add one). The Playwright base image
# already holds Chromium and its system libraries; its tag must match the
# playwright version in uv.lock.
FROM mcr.microsoft.com/playwright/python:v1.64.1-noble

COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_PROJECT_ENVIRONMENT=/app/.venv \
    PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev

COPY . .
RUN SECRET_KEY=build-only python manage.py collectstatic --no-input

# One gunicorn worker with 4 threads: one process keeps memory low on the free
# plan, and Send now's background thread runs inside it. A worker service, if
# you add one back, overrides this command (see render.yaml).
# Migrations go over Neon's direct address (DATABASE_URL_UNPOOLED); the app
# itself uses the pooled DATABASE_URL.
CMD ["sh", "-c", "DATABASE_URL=\"${DATABASE_URL_UNPOOLED:-$DATABASE_URL}\" sh -c 'python manage.py migrate --no-input && python manage.py createcachetable' && gunicorn config.wsgi --bind 0.0.0.0:${PORT:-10000} --workers 1 --threads 4 --timeout 120"]

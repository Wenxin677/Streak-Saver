# One image for the web service and the worker. The Playwright base image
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

# Overridden per service in render.yaml.
CMD ["sh", "-c", "python manage.py migrate --no-input && python manage.py createcachetable && gunicorn config.wsgi --bind 0.0.0.0:${PORT:-10000} --workers 2 --timeout 120"]

#!/usr/bin/env bash
# Local setup: install, collect static files, create tables.
set -o errexit
uv sync --frozen --no-dev
uv run playwright install chromium     # the browser the worker drives
uv run python manage.py collectstatic --no-input
uv run python manage.py migrate --no-input
uv run python manage.py createcachetable

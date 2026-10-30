# Streak Saver: first build
- Date: 2026-10-30
- Type: feat
- Related: ADR-0001, ADR-0002, testing/strategy.md
## Problem
A new project that keeps TikTok streaks alive: one TikTok account, the chat inbox, streak detection, and an automatic sticker at a set time. The structure should follow the Computer Science A project, without its settings and features.
## Approach (and alternatives rejected)
Copied the architecture (Django + htmx monolith, `core/`, `accounts` throttle, design system, docs rules) and left out all business features. New apps `inbox` and `streaks`. TikTok through a headless browser ([ADR-0001](../../decisions/ADR-0001-tiktok-via-browser.md)); a worker service sends at the set time ([ADR-0002](../../decisions/ADR-0002-worker-on-render.md)). Rejected: private HTTP endpoints, and a fake-only scaffold.
## Files touched
Everything (new repository). `config/`, `core/`, `accounts/`, `inbox/`, `streaks/`, `templates/`, `assets/`, `docs/`, `Dockerfile`, `render.yaml`.
## Verification
- `uv run python manage.py test`: 44 tests pass (includes the page script in Chromium).
- `uv run ruff check .` and `ruff format --check .`: clean.
- The app was run locally with the fake TikTok and its pages were checked in a browser.
- **Not verified:** the real TikTok page (selectors), real sends, the Docker image, the Render deploy.
## Follow-ups
See [backlog](../../backlog.md). First real run must be a manual test (testing/strategy.md).

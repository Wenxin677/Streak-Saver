# Shared docs, env vars and CI for the 2026-10-31 batch
- Date: 2026-10-31
- Type: chore
- Related: the ten changes of 2026-10-31 listed in INDEX.md
## Problem
Ten changes were built in parallel. To merge without conflicts, none of them edited the shared docs, `.env.example`, `render.yaml` or `README.md`; each listed what those need in its own change doc.
## Approach (and alternatives rejected)
One change applies every "Docs to update after merge" list: INDEX, backlog (three items closed, five added), threat model (T11 to T14), testing strategy, architecture (overview, inbox, streaks, deployment), README, `.env.example`, `render.yaml` env group. It also adds a CI workflow (ruff, migration check, tests on every pull request), approved by the owner with this batch. It touches no file the ten changes touch, so it merges cleanly in any order; merge it last so the docs describe merged code.
## Files touched
`docs/INDEX.md`, `docs/backlog.md`, `docs/security/threat-model.md`, `docs/testing/strategy.md`, `docs/architecture/overview.md`, `docs/architecture/components/{inbox,streaks,deployment}.md`, `README.md`, `.env.example`, `render.yaml`, `.github/workflows/ci.yml`, this file.
## Verification
- All ten branches plus this one merged onto `claude/focused-hamilton-raz7cr` without conflicts, in forward and reverse order (same tree).
- On the merged tree: `ruff check .`, `ruff format --check .` and `makemigrations --check --dry-run` clean; the full test suite passed.
- Not verified: the CI workflow on GitHub (it has not run yet), the Render env group.
## Follow-ups
See the backlog rows added here.

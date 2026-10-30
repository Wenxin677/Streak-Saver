# Documentation System

All changes, tests, failures, and successes are recorded in small, focused files under `/docs`. **Never** create one large log file. Read `docs/INDEX.md` first, then open only the files relevant to the task.

File templates live in [doc-templates.md](doc-templates.md).

## Structure

```
docs/
├── INDEX.md                  # Map of the docs tree + one-line summary per file. Read first.
├── rules/                    # Operating rules referenced from the root rules file
├── architecture/
│   ├── overview.md           # System shape, components, data flow (kept current)
│   └── components/
│       └── <component>.md    # One file per major component
├── decisions/
│   └── ADR-NNNN-<slug>.md    # Architecture Decision Records, one per decision
├── changes/
│   └── YYYY/
│       └── YYYY-MM-DD-<slug>.md   # One file per meaningful change
├── testing/
│   ├── strategy.md           # How the project is tested, tools, coverage goals
│   └── runs/
│       └── YYYY-MM-DD-<slug>.md   # Notable test / load / security test results
├── failures/
│   └── YYYY-MM-DD-<slug>.md  # What failed, root cause, fix, prevention
├── security/
│   └── threat-model.md       # Assets, threats, mitigations (kept current)
├── backlog.md                # Known issues, tech debt, deferred ideas
└── CHANGELOG.md              # User-facing summary per release (Keep a Changelog format)
```

## Rules

- One topic per file. If a file exceeds ~200 lines, split it and update `INDEX.md`.
- Every new file gets a one-line entry in `INDEX.md`.
- Filenames: lowercase, kebab-case, ISO 8601 dates.
- Write for a reader with no context: what, why, outcome. Be concise.
- Failures are documented as thoroughly as successes. A failed approach is valuable information.
- Update living documents (`overview.md`, `threat-model.md`) when reality changes; don't let them drift.

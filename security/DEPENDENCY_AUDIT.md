# Dependency audit

Measured 2026-12-22. Versions are from `uv.lock` (commit `8a66e9d`) and
`package-lock.json`. A clean result means no *published* advisory was matched on that day.

## Commands

```bash
# Production set (what the Docker image installs)
uv export --frozen --no-hashes --no-dev > req.txt
uvx pip-audit -r req.txt --no-deps --disable-pip

# Every group (adds dev and laptop)
uv export --frozen --no-hashes --all-groups > req-all.txt
uvx pip-audit -r req-all.txt --no-deps --disable-pip

# npm
npm audit --package-lock-only
```

Write `req*.txt` outside the repository or delete them afterwards. The `pip-audit`
version used was not recorded.

## Results

| Set | Result |
|---|---|
| Production, before the upgrade | Django 6.1.2: 11 CVEs |
| Production, after Django 6.1.4 (`0b3cb7b`) | "No known vulnerabilities found" |
| All groups | one finding: pillow 13.0.0 |
| npm | 0 vulnerabilities |

### Django (fixed)

| Fixed in | CVEs |
|---|---|
| 6.1.3 | CVE-2026-111211, CVE-2026-111362, CVE-2026-114582, CVE-2026-113593 |
| 6.1.4 | CVE-2026-132092, CVE-2026-132809, CVE-2026-115868, CVE-2026-127929, CVE-2026-124827, CVE-2026-119642, CVE-2026-125673 |

They were not triaged one by one for exploitability in this app.

### pillow 13.0.0 (open)

- CVE-2026-137940 / GHSA-rr9w-vmjp-9cg9: a crash (denial of service) in `ImageMath`
  divide or modulo with `INT32_MIN / -1`.
- No fixed version is published; 13.0.0 is the latest release.
- Laptop dependency group only, not in the production image.
- `grep -rn ImageMath` finds no use in the repository, so it is not reachable through
  this code. Use inside third-party packages was not checked.
- Action: watch for a fixed release, then `uv lock --upgrade-package pillow`.

## Locked versions

Production (`--no-dev`):

| Package | Version | Note |
|---|---|---|
| django | 6.1.4 | direct |
| dj-database-url | 3.1.2 | direct |
| gunicorn | 26.2.0 | direct |
| psycopg, psycopg-binary | 3.3.6 | direct (`psycopg[binary]`) |
| whitenoise | 6.12.0 | direct |
| playwright | 1.64.1 | direct; see below |
| cryptography | 50.0.2 | direct; see below |
| asgiref | 3.13.0 | transitive |
| sqlparse | 0.6.0 | transitive |
| tzdata | 2026.6 | transitive, Windows only |
| greenlet | 3.5.6 | transitive |
| pyee | 14.0.0 | transitive |
| typing-extensions | 4.16.0 | transitive |
| cffi | 2.1.1 | transitive |
| pycparser | 3.12 | transitive |

Dev and laptop groups:

| Package | Version |
|---|---|
| ruff (dev) | 0.17.3 |
| opencv-python | 5.0.0.93 |
| pillow | 13.0.0 |
| pyautogui | 0.9.54 |
| numpy | 2.5.4 |
| mouseinfo | 0.1.3 |
| pygetwindow | 0.0.9 |
| pymsgbox | 2.0.1 |
| pyperclip | 1.11.0 |
| pyrect | 0.2.0 |
| pyscreeze | 1.0.1 |
| pytweening | 1.2.0 |
| pyobjc-core, -framework-cocoa, -framework-quartz (macOS) | 13.0 |
| rubicon-objc (macOS) | 0.5.7 |
| python3-xlib (Linux) | 0.15 |

npm (`package.json`): `@neon/config` 1.9.6 and `@neon/env` 1.6.6, for the Neon CLI, not
the site. `neon.ts` imports `@neon/config`; no file in the repository imports
`@neon/env`.

## Other observations

| Item | Detail | Finding |
|---|---|---|
| `cryptography` | production dependency with no import in any `.py` | INFRA-4 |
| `playwright` | in production dependencies, but only tests and the laptop helper use it | INFRA-4 |
| Laptop installs | the bundle's generated `pyproject.toml` keeps `>=` ranges and ships no lock, so laptops can receive versions other than those above, and this audit does not cover what they actually installed (`inbox/laptop_install.py`, `bundle_zip`) | HELP-4 |
| htmx | vendored 2.0.11 (`assets/js/htmx.min.js`); not covered by either tool. Advisory status UNVERIFIED | FE-9 |
| Base image | `mcr.microsoft.com/playwright/python:v1.64.1-noble`, pinned by tag, not digest; OS packages not scanned | INFRA-4 |
| uv image | `ghcr.io/astral-sh/uv:0.11.32`, pinned by tag | - |
| uv installer on laptops | unversioned `astral.sh/uv/install.sh` / `.ps1`, run only after the owner says yes | ADR-0011 |
| CI actions | `actions/checkout@v4`, `astral-sh/setup-uv@v6`: tags, not commit SHAs | INFRA-5 |
| Automation | no dependency scanning or Dependabot in CI | INFRA-6 |

The cadence for repeating this audit is in
[SECURITY_OPERATIONS.md](SECURITY_OPERATIONS.md#maintenance).

# Security audit and hardening
- Date: 2026-12-22
- Type: security
- Related: ../../../security/SECURITY_AUDIT_REPORT.md, ../../../security/REMEDIATION_LOG.md

## Problem
A pre-launch audit found outdated Django, missing browser protections, unchecked input that caused server errors, and weak spots listed in the audit report.

## Approach (and alternatives rejected)
- Fixed the low-risk findings and updated Django to 6.1.4. Each fix is listed with its commit in the remediation log.
- Removed the `DJANGO_ALLOW_ASYNC_UNSAFE` override (added by 2026-11-01-async-guard-stuck-lock.md): the server no longer runs a browser.
- Rejected for now: changes to sign-up, lock-out, sessions, hashing, CI, the container and helper signing. They need the owner's approval.

## Files touched
- See `security/REMEDIATION_LOG.md`.

## Verification
- See `security/SECURITY_TEST_RESULTS.md`. Full suite on the final code: 1202 tests OK (SQLite).
- Not verified: PostgreSQL, a Docker build, the live site.

## Follow-ups
- Open items and owner actions: `security/PRODUCTION_SECURITY_CHECKLIST.md`.

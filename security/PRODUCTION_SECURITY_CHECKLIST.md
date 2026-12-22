# Production security checklist

Date: 2026-12-22, commit `bfd583d`. Evidence per topic:
[SECURITY_AUDIT_REPORT.md](SECURITY_AUDIT_REPORT.md#28-item-checklist).

## Final status

**CONDITIONALLY READY.** No unresolved Critical or High finding was found.

This is **not** SECURE FOR DEPLOYMENT, because:

- Medium items are open: AUTH-1 (lock-out can be used against the owner), AUTH-2 (no
  password change or recovery), AUTH-3 (open first-account sign-up). HELP-1 (unsigned
  helper updates) is accepted per ADR-0012.
- Several items are unverified: production settings, Render and Neon behaviour, the
  Docker image, everything PostgreSQL-specific, and the live site.

## Readiness gate

| Question | Answer |
|---|---|
| No open Critical or High finding? | Yes (of those found) |
| No open Medium finding? | No |
| Tests pass on the final tree? | Yes, 1202 on SQLite (one earlier run crashed, cause not proven) |
| Tested on PostgreSQL? | No |
| `check --deploy` clean with `DEBUG` off? | Yes (`W021` silenced) |
| Production dependencies free of published advisories? | Yes (as of 2026-12-22) |
| All dependency groups free of advisories? | No (pillow, DEP-1) |
| Security headers, HTTPS redirect, HSTS on the live site? | Unverified (test client only) |
| `DEBUG` off in production? | Unverified |
| `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` strict in production? | Unverified |
| Sign-up closed in production? | Unverified |
| No secret in the repository or history? | Unverified (regex scans found none) |
| Database TLS, least privilege, backups? | Unverified |
| Docker image builds and starts? | Unverified |
| Health check passes under SSL redirect? | Unverified |
| Rate limiting on all abusable endpoints? | No (log-in only) |
| Security monitoring and alerting? | No (lock-out warning only) |
| Independent review of every change? | No (`bfd583d`) |
| 3D companion checked in a real browser? | Unverified (its files are unchanged) |

## Owner actions before deploy

- [ ] Confirm the owner account exists in production and `SIGNUP_OPEN` is unset.
- [ ] Confirm `ALLOWED_HOSTS` holds only your host names.
- [ ] Confirm `DEBUG` is unset.
- [ ] Check Neon backups and retention, and that the connection requires TLS; note a
      restore point.
- [ ] Merge and deploy: **not done**. A push to `main` deploys.
- [ ] After deploy: log-in page loads over HTTPS, Render health check passes, logs are
      clean, one chat read and one send work, the Streaks page and companion look right.
- [ ] Expect lock-out counters to reset once.

Routine release steps: [SECURITY_OPERATIONS.md](SECURITY_OPERATIONS.md#release-checklist).

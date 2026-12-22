# Remediation log

Date: 2026-12-22. Fixes in `07274d3..bfd583d`, oldest first. Finding details and status:
[SECURITY_AUDIT_REPORT.md](SECURITY_AUDIT_REPORT.md). Test results:
[SECURITY_TEST_RESULTS.md](SECURITY_TEST_RESULTS.md). Nothing here has been merged to
`main` or deployed as part of this work.

## Rollback

`git revert <hash>`, then run the tests. No commit adds a migration. Rollbacks were not
rehearsed. Where two commits touch the same code, revert the later one first
(`4748976` before `30c4b3a`; `daaca5e` before `702fcc3`; `acb085d` before `9a7615c`;
`06d85cb` before `3185bec` or `c8f8fa9`, whose hostile-input tests need it). Reverting a
security fix brings the finding back.

## Fixes

| Commit | Finding | Files | What changed | Side effects |
|---|---|---|---|---|
| `0b3cb7b` | INFRA-1 | `uv.lock` | Django 6.1.2 to 6.1.4 | Django patch-release behaviour changes apply on the next build |
| `5c59890` | INFRA-20 | `.dockerignore` | exclude env variants, `node_modules`, tooling folders, caches, snapshots | those files are no longer in the image |
| `3185bec` | AUTH-8 | `streaks/services.py`, `streaks/tests/test_streak_count.py` | `record_laptop_sends` is one transaction; chats locked with `select_for_update` in pk order | lock effective on PostgreSQL only; concurrent reports of the same chat wait |
| `9a7615c` | AUTH-9 | `inbox/services.py`, `inbox/tests/test_import.py` | `MAX_CHATS_PER_ACCOUNT = 5000` | an import past the cap is refused and stores nothing |
| `4e3d503` | HELP-6, AUTH-10 | `inbox/views.py`, `inbox/admin.py`, tests | `never_cache` on installer, bundle and `install.sh`; removed the stale admin `exclude` | downloads are `no-store`, fetched in full each time |
| `1c9012e` | FE-1, FE-2, INFRA-2 | `config/settings.py`, `config/middleware.py`, `core/tests/test_security_headers.py` | CSP `base-uri`, `form-action`, `object-src`; `browser_feature_limits` adds `Permissions-Policy` and `Cross-Origin-Resource-Policy: same-origin`; removed the async override | other sites cannot load this site's resources; camera, microphone, geolocation, payment, USB are off; ORM use inside an event loop now raises |
| `30c4b3a` | FE-3 | `assets/js/profile-card.js`, test | a stashed card is shown only if it is the expected card for the account, without scripts, frames or handlers | a rejected stash is dropped and the card is fetched |
| `702fcc3` | FE-4 | `assets/js/send-all.js`, test | saved run accepted only for this page's helper address | a mismatched saved run is discarded |
| `daaca5e` | FE-4 | `assets/js/send-all.js`, test | both addresses must equal exactly what the page names | same |
| `4748976` | FE-3 | `assets/js/profile-card.js`, test | also reject script and style inside `svg` | same |
| `acb085d` | AUTH-9 | `inbox/services.py`, test | the cap counts visible chats only | stored rows can exceed 5000 through hidden rows |
| `8a66e9d` | INFRA-20 | `.gitignore`, `.dockerignore` | ignore `*.sqlite3`; keep `security/` and `docs/` out of the image | none expected |
| `bdd7940` | HELP-8, AUTH-8 doc | `security/`, `docs/security/threat-model.md` | threat model, dependency audit, operations guide; corrected T8, T18, T22 | documentation only |
| `06d85cb` | INPUT-1 to 4 | `inbox/views.py`, `inbox/services.py`, test | catch over-deep JSON; refuse NUL and surrogates in reports; one transaction for the sends view; strip NUL from imported text and account names, reject a NUL avatar link | malformed requests get 400 and save nothing |
| `c8f8fa9` | tests | `core/tests/test_security_access.py` | route inventory, access, two-user, CSRF, admin and hostile-input tests | a new route fails the tests until classified |
| `bfd583d` | AUTH-11 | `accounts/throttle.py`, test | the cache key holds a keyed hash of the username | existing lock-out counters and active locks reset once at deploy |

# Count "today" in the owner's time zone
- Date: 2026-10-31
- Type: fix
- Related: 2026-10-31-send-now
## Problem
`services.local_now` counts days in `Schedule.timezone`, which defaults to "UTC" and could only be edited on the Auto-reply page, locked while `SCHEDULE_ENABLED` is false. Send now therefore counted in UTC: for an owner in Asia/Phnom_Penh (UTC+7), a send at 20:00 and another at 06:00 the next local morning fall on the same UTC day, the second said "Already sent today" and the streak was lost.
## Approach (and alternatives rejected)
- The time zone field moved from `ScheduleForm` to `SendSettingsForm` (the "What to send" card). Same `Schedule.timezone` field, no migration. `ScheduleForm` inherits it, so the Auto-reply page still works.
- A small script in `assets/js/app.js` pre-selects the browser's zone when the saved value is still "UTC" and says so. Nothing is saved until the owner presses Save. `textContent` only, no inline styles (CSP `self`).
- Rejected: changing the model default (would need a migration and guess for existing rows); detecting the zone on the server.
## Files touched
`streaks/forms.py`, `assets/js/app.js` (appended), `streaks/tests/test_send_timezone.py` (new), this doc.
## Verification (commands run + results)
- `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py test`: the new tests pass; two existing tests fail for reasons outside the files this change owns (see Follow-ups).
- `uv run ruff check .` and `uv run ruff format --check .`: clean. `makemigrations --check --dry-run`: no changes.
- Not verified: the browser script in a real browser.
## Follow-ups
- `streaks/tests/test_send_now.py::test_send_settings_save_without_the_schedule` posts no `timezone`, which is now required: add `"timezone": "UTC"` to its POST data.
- `streaks/tests/test_views.py::test_home_lists_only_streak_chats` asserts "Sam" is not in the page, but the time zone select now lists "Pacific/Samoa" and "America/Samarra". That assertion needs a different contact name (for example one that is not a substring of a zone name).
- `streaks/views.py` shows a generic "Pick an emoji." for any invalid send-settings form, so a bad time zone gets a misleading message.
## Docs to update after merge
- `docs/architecture/**` (streaks): the time zone is part of the send settings (the "What to send" card), not only the schedule.
- `docs/backlog.md`: close "Send now counts days in UTC" if listed.
- No new env vars, no threat-model rows.

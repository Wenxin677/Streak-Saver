# T06: Power-aware warm window

- Status: built, PR pending
- Depends on: T05 merged; idea 10, decision 4
- Branch: `feat/power-aware-warm`; one PR
- Unverified against real laptops: the Battery Status API (`navigator.getBattery()`) exists only in Chromium browsers (Chrome, Edge); Firefox and Safari have none, and a browser may report a desktop with no battery as charging at 100%. Unreadable is treated as plugged in. Code defensively.

## 1. Goal and out of scope
The site reports the laptop's power state with each heartbeat; the helper applies the owner's power mode and decides whether a warm window is kept, how long it stays idle, and whether the light top refresh may run.
Out of scope: the top refresh itself (T08; here only the rule and the plumbing), more than one window (T07), any idle time as a setting.

## 2. Decisions made
- **The helper decides, the site reports.** The site sends the battery reading and the owner's chosen mode; the pure function `warm.policy_for` in the helper turns them into a policy. The site never computes the policy.
- **Mode is stored in the browser** (`localStorage` key `nyroPowerMode`: `auto` default, `full`, `min`), like the other Settings switches; no schema change, no helper file. The helper keeps the last value it was sent in memory; a helper restart falls back to `auto` until the next beat (30 s at most).
- **Rules** (decision 4, fixed constants, not settings):
  - Plugged in (or unreadable in `auto` and `full`): keep warm, idle close `IDLE_PLUGGED_S = 600`, top refresh allowed.
  - On battery: keep warm, idle close `IDLE_BATTERY_S = 180`, top refresh off.
  - On battery and level below `LOW_BATTERY = 0.20`: no warm window kept (an open idle one closes at the next tick); Read now and Send now launch on demand as before. Applies in every mode, including Always full.
  - `full` acts as plugged in (except the low-battery rule); `min` acts as on battery even when plugged in.
  - Charging at any level counts as plugged in.
- **Invalid power or mode is a 400** for the whole beat (bugs show up in tests); missing keys mean "unreadable" and `auto`.
- **Spoofed heartbeat, stated honestly:** `/warm` keeps the token, exact `Origin` and loopback `Host` checks. A web page without the token cannot send one. A program running as the owner can read the token file and claim "plugged in, full" to keep a hidden TikTok window open longer (battery and memory use only; it cannot read or send through `/warm`). That program could already start runs with the token, so this adds no new power; recorded as an accepted risk under T16 in the threat model.
- `HELPER_VERSION` = main's value + 1. Skew: a T05 helper ignores the new keys (T05 rule), so it keeps the 10-minute rule; a T06 helper with a T05 site gets no power keys and acts as plugged in, `auto`.

## 3. Steps in order
1. `laptop/warm.py`: add `Policy`, `policy_for`, the constants and `MODES`; `WarmPool.beat` takes `power` and `mode`; `tick()` uses the last policy for the idle limit and for whether a window is wanted.
2. `laptop/helper.py`: parse and validate `power` and `mode` in the `/warm` handler; pass them to `pool.beat`; add `policy` to the 200 answer.
3. `assets/js/warm.js`: read the battery, send it and the mode with each beat; send an extra beat (throttled, only while visible and focused) on `chargingchange` and on `levelchange` when the level crosses 20%.
4. Settings: power mode radio group in `templates/inbox/connection.html` (the Advanced card, below `warm-toggle`); persistence in `assets/js/settings.js`.
5. Tests, then docs: amend the T05 ADR with a "Power" section (no new ADR: same concurrency model; the API change is additive); change note `docs/changes/2026/<date>-power-aware-warm-window.md`; `docs/INDEX.md`; `laptop-bot.md` warm-window section; `threat-model.md` T16 row (spoofed beat accepted risk); `docs/testing/strategy.md`.

## 4. Interfaces
`laptop/warm.py`:
- `MODES = ("auto", "full", "min")`, `IDLE_BATTERY_S = 180`, `LOW_BATTERY = 0.20`.
- `@dataclass(frozen=True) class Policy: keep_warm: bool; full_power: bool; idle_s: int; top_refresh: bool`. `full_power` is true when the plugged-in rules apply (T07 uses it).
- `policy_for(mode: str, charging: bool | None, level: float | None) -> Policy`. `charging is None` means unreadable, so plugged in. Low battery is `charging is False and level is not None and level < LOW_BATTERY`.
- `WarmPool.beat(profile, *, power=None, mode="auto") -> list[dict]`; `WarmPool.policy -> Policy` (last computed; `policy_for("auto", None, None)` before any beat).
`laptop/helper.py` `POST /warm` body additions (still one object under `WARM_MAX_BODY`):
- `power`: missing, `null`, or `{"charging": true|false|null, "level": number|null}`; `level` finite, `0 <= level <= 1`. Anything else, or a bool for `level`, is 400 `{"error": "power must be charging and level."}`.
- `mode`: missing or one of `MODES`; else 400 `{"error": "mode must be auto, full or min."}`.
- 200 answer: `{"warm": [...], "policy": {"keep_warm": bool, "full_power": bool, "idle_s": int, "top_refresh": bool}}`.
- Logged: only the policy changes, as fixed words ("Nyro power: plugged | battery | low battery"). Never the level, never a key.
`assets/js/warm.js`:
- `readPower()` returns a promise of `{charging, level}` or `null`: `null` when `navigator.getBattery` is missing, throws, rejects, or takes over 2 s. The `BatteryManager` is fetched once and reused; its values are read at each beat.
- Mode from `localStorage` `nyroPowerMode`; anything but `full`/`min` sends `auto`.
Settings markup (connection.html): `<fieldset class="set-tile">` with `<legend class="set-strong">Power use</legend>` and three `<input type="radio" name="power-mode">` with ids `power-auto` (checked by default), `power-full`, `power-min`, each with a `<label for>`: "Automatic (less on battery)", "Always full", "Always save battery". Meta line: "On battery Nyro closes the hidden window after about 3 minutes and does not watch for new chats. Below 20% battery it opens TikTok only when you press a button. Saved in this browser." `settings.js` saves the choice to `nyroPowerMode` and dispatches `nyro:power` so warm.js sends a beat at once.

## 5. Invariants and edge cases
- A policy change never closes a busy window; it closes after the job, at the next tick.
- Low battery while a read is waiting on an opening window: the open continues; the window closes after the job.
- Level exactly 0.20 is not low; 0.19 is. `charging: true, level: 0.05` is plugged in.
- Unreadable battery (`power` null or missing) means plugged in in `auto` and `full`. Owner decision after review: in `min` (Always save battery) it means on battery, so a person who chose it always gets the battery policy.
- `min` plus plugged in: idle 180 s, top refresh off.
- Battery API promise never resolving: the 2 s limit sends the beat with `power: null`.
- Several tabs disagreeing (one reports battery, one unreadable): the latest beat wins; at most 30 s of difference.
- The policy only matters for warm windows; cold reads and sends behave exactly as before.

## 6. Tests (by behaviour name)
`laptop/test_warm.py`: `test_unreadable_battery_acts_as_plugged_in`, `test_plugged_in_keeps_warm_ten_minutes_with_top_refresh`, `test_on_battery_closes_after_three_minutes_without_top_refresh`, `test_below_twenty_percent_keeps_no_window`, `test_below_twenty_percent_applies_in_always_full`, `test_charging_at_low_level_is_plugged_in`, `test_always_minimized_acts_as_battery_when_plugged_in`, `test_always_full_acts_as_plugged_in_on_battery`, `test_exactly_twenty_percent_is_not_low`, `test_a_low_battery_beat_closes_an_idle_window_at_the_next_tick`, `test_a_low_battery_beat_never_closes_a_busy_window`.
`laptop/test_helper_scan.py`: `test_warm_power_must_be_bools_and_a_level`, `test_warm_level_out_of_range_is_400`, `test_warm_bad_mode_is_400`, `test_warm_answer_carries_the_policy`, `test_warm_power_level_is_never_logged`.
`inbox/tests/test_warm_beat.py`: `test_the_beat_carries_charging_and_level`, `test_no_battery_api_sends_null_power`, `test_a_hanging_battery_api_still_beats`, `test_the_beat_carries_the_saved_mode`, `test_a_charging_change_sends_a_beat_when_visible`.
`inbox/tests/test_settings_a11y.py`: `test_power_mode_is_a_labelled_radio_group`.

## 7. Do-not list
No idle-time setting, no mode stored on the server or in a helper file, no battery logic in the page beyond reading and reporting, no new endpoint, no dependency, no schema or CI change. Do not log the battery level. Do not reopen decision 4.

## 8. Acceptance criteria
`uv sync --frozen`; `uv run ruff check .`; `uv run ruff format --check .`; `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py makemigrations --check --dry-run` (no changes); `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py test` all green with the tests above. `HELPER_VERSION` is main's value + 1. The ADR from T05 has a Power section; the change note and INDEX entry exist; the threat model names the spoofed-beat risk. Diff scanned for attribution.

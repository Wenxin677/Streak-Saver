# Stale-window tests passed only on a machine that had been up for 15 minutes

- Date: 2026-12-13
- Status: fixed

## What failed
After the warm window change (PR 105 series, task T05) merged, the CI run on `main` failed in two tests of `laptop/test_warm.py`: `test_a_signin_found_by_the_stale_reload_stays_a_signin` and `test_a_stale_window_reloads_before_the_job_in_the_owner_thread`. The same tests had passed on the pull request.

## Root cause
Both tests marked a window stale by setting `loaded_at = 0.0`. The window code treats a page as stale when `time.monotonic() - loaded_at > STALE_S` (900 s). `time.monotonic()` counts from the machine's start, so a stale window was only seen once the machine had been up for more than 15 minutes. A fresh runner is below that, a longer-lived one is above it.

## Fix
The tests now set `loaded_at = time.monotonic() - warm.STALE_S - 1`, which is stale on any machine. No test was skipped, removed or weakened.

## Prevention
A test that needs a "long ago" time sets it relative to the clock the code reads, never to a fixed number such as 0.

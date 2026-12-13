"""The "run all accounts" list in assets/js/run-all.js, driven in a real Chromium.
The per-account senders, the helper and the site are stubs (fetch is replaced and
the clock is fake), so the 5 second gap and the 10 second retry are exact."""

import json
from pathlib import Path
from unittest import SkipTest

from django.test import SimpleTestCase

from streaks.tests.test_missing_popup import launch

SCRIPT = Path(__file__).resolve().parents[2] / "assets/js/run-all.js"
HELPER = "http://127.0.0.1:18765"

# Ana (1), Bo (2, in use), Cy (3) are linked; Di (4) is not.
ACCOUNTS = [(1, "", "Ana", True), (2, "b", "Bo", True), (3, "c", "Cy", True)]
ROWS = ACCOUNTS + [(4, "d", "Di", False)]


def row(pk, profile, label, linked):
    return (
        f'<li data-account-row="{pk}" data-profile="{profile}" '
        f'data-linked="{"1" if linked else ""}">'
        f"<span data-account-status>{'Ready' if linked else 'Not connected'}</span>"
        '<svg data-account-ring viewBox="0 0 36 36"><circle class="acct-ring-bar" '
        'cx="18" cy="18" r="15" pathLength="100"></circle></svg></li>'
    )


def pick(pk, profile, label, linked):
    return (
        f'<input type="checkbox" id="p{pk}" data-run-all-pick value="{pk}" '
        f'data-profile="{profile}" checked><label for="p{pk}">{label}</label>'
    )


PAGE = (
    f'<div id="autoread" hidden data-url="{HELPER}" data-account="2" '
    'data-profile="b"></div>'
    "<ul>"
    + "".join(row(*r) for r in ROWS)
    + "</ul>"
    + "<div data-run-all><fieldset><legend>Send all to</legend>"
    + "".join(pick(*a) for a in ACCOUNTS)
    + "</fieldset>"
    + '<button type="button" data-send-all-accounts '
    'data-send-list="/streaks/send-list/0/">Send all</button>'
    + '<button type="button" data-read-all-accounts>Read all</button>'
    + '<button type="button" data-run-all-resume hidden>Resume</button>'
    + "<p data-run-all-status hidden></p></div>"
    + '<p aria-live="polite" data-run-all-live></p>'
)

FAKE = """
(cfg) => {
  window.sendCalls = []; window.readCalls = []; window.stops = [];
  window.announced = []; window.listCalls = [];
  window.script = cfg.script;
  window.hold = null; window.release = null;
  window.statusData = cfg.status;
  const next = (kind, pk) => {
    const q = (window.script[kind] || {})[pk];
    return q && q.length ? q.shift() : { ok: true, kind: "", sent: 1, failed: 0 };
  };
  window.nyroSendFor = (a) => {
    window.sendCalls.push({ account: a.account, profile: a.profile,
      handles: a.handles, emoji: a.emoji, at: Date.now() });
    if (window.hold === a.account) return new Promise((r) => { window.release = r; });
    return Promise.resolve(next("send", a.account));
  };
  window.nyroReadFor = (a) => {
    window.readCalls.push({ account: a.account, profile: a.profile, at: Date.now() });
    return Promise.resolve(next("read", a.account));
  };
  window.fetch = (url, opts) => {
    opts = opts || {};
    const method = opts.method || "GET";
    let status = 200, data = {};
    if (url.startsWith("http://127.0.0.1")) {
      const path = url.replace("http://127.0.0.1:18765", "");
      if (path === "/status") data = window.statusData;
      else if (path === "/stop") {
        window.stops.push({ method, auth: (opts.headers || {}).Authorization });
        status = 202;
      }
    } else {
      const m = url.match(/send-list\\/(\\d+)\\//);
      window.listCalls.push(url);
      const info = cfg.lists[m[1]];
      if (!info) status = 404;
      else data = { account: +m[1], profile: "", label: "", linked: info.linked,
                    handles: info.handles, emoji: false };
    }
    return Promise.resolve({
      status, ok: status < 400,
      text: () => Promise.resolve(JSON.stringify(data)),
      json: () => Promise.resolve(data),
    });
  };
  localStorage.setItem("laptopHelperToken", "tok");
  const live = document.querySelector("[data-run-all-live]");
  new MutationObserver(() => window.announced.push(live.textContent))
    .observe(live, { childList: true, characterData: true, subtree: true });
}
"""

STATUS = {
    "running": False,
    "scanning": False,
    "busy": None,
    "warm": [],
    "can_send": True,
    "can_scan": True,
    "version": 36,
}
LISTS = {
    "1": {"linked": True, "handles": ["@a1", "@a2"]},
    "2": {"linked": True, "handles": ["@b1"]},
    "3": {"linked": True, "handles": ["@c1"]},
}


def drive(actions, *, script=None, status=None, lists=None, before=None):
    """Load the page, run `actions(page)`, return its result. `before(page)` runs
    ahead of the script (it can seed localStorage)."""
    from playwright.sync_api import sync_playwright

    cfg = {
        "script": script or {},
        "status": status or STATUS,
        "lists": lists or LISTS,
    }
    html = "<!doctype html><html><body>" + PAGE + "</body></html>"
    with sync_playwright() as pw:
        try:
            browser = launch(pw)
        except Exception as exc:  # noqa: BLE001
            raise SkipTest(f"no Chromium: {type(exc).__name__}") from exc
        try:
            page = browser.new_page()
            page.clock.install(time=1_700_000_000_000)
            page.route(
                "http://site.test/**",
                lambda route: route.fulfill(content_type="text/html", body=html),
            )
            page.goto("http://site.test/", wait_until="load")
            page.clock.pause_at(1_700_000_005_000)  # time now moves only with run_for
            page.evaluate(FAKE, cfg)
            if before:
                before(page)
            page.add_script_tag(path=str(SCRIPT))
            settle(page)
            return actions(page)
        finally:
            browser.close()


def settle(page):
    page.wait_for_timeout(60)


def tick(page, ms):
    """Move the fake clock on, letting promises settle before and after."""
    settle(page)
    page.clock.run_for(ms)
    settle(page)


def sends(page):
    return [c["account"] for c in page.evaluate("window.sendCalls")]


def reads(page):
    return [c["account"] for c in page.evaluate("window.readCalls")]


def status_of(page, pk):
    return page.inner_text(f'[data-account-row="{pk}"] [data-account-status]')


def saved(page):
    raw = page.evaluate("localStorage.getItem('nyroRunAll')")
    return json.loads(raw) if raw else None


class RunAllBrowserTests(SimpleTestCase):
    def test_send_all_runs_ticked_accounts_in_order_with_a_gap(self):
        def go(page):
            page.click("[data-send-all-accounts]")
            settle(page)
            seen = [sends(page), page.inner_text("[data-send-all-accounts]")]
            tick(page, 4999)
            seen.append(sends(page))
            tick(page, 1)
            seen.append(sends(page))
            tick(page, 5000)
            seen.append(sends(page))
            calls = page.evaluate("window.sendCalls")
            seen.append(
                [calls[1]["at"] - calls[0]["at"], calls[2]["at"] - calls[1]["at"]]
            )
            seen.append(calls[0]["handles"])
            seen.append(page.inner_text("[data-send-all-accounts]"))
            return seen

        seen = drive(go)
        # The account in use (Bo, 2) goes first, then the others by number.
        self.assertEqual(seen[0], [2])
        self.assertEqual(seen[1], "Stop all")
        self.assertEqual(seen[2], [2])
        self.assertEqual(seen[3], [2, 1])
        self.assertEqual(seen[4], [2, 1, 3])
        self.assertEqual(seen[5], [5000, 5000])
        self.assertEqual(seen[6], ["@b1"])
        self.assertEqual(seen[7], "Send all")

    def test_unticked_accounts_are_skipped(self):
        def go(page):
            page.uncheck('[data-run-all-pick][value="1"]')
            page.click("[data-send-all-accounts]")
            settle(page)
            tick(page, 5000)
            tick(page, 5000)
            return sends(page), page.inner_text("[data-run-all-status]")

        order, text = drive(go)
        self.assertEqual(order, [2, 3])
        self.assertEqual(text, "All done")

    def test_unticking_every_account_disables_send_all(self):
        def go(page):
            for pk in (1, 2, 3):
                page.uncheck(f'[data-run-all-pick][value="{pk}"]')
            return page.is_disabled("[data-send-all-accounts]")

        self.assertTrue(drive(go))

    def test_a_sign_in_problem_pauses_the_rest(self):
        def go(page):
            page.click("[data-send-all-accounts]")
            settle(page)
            tick(page, 5000)
            tick(page, 60000)
            return {
                "sends": sends(page),
                "row": status_of(page, 1),
                "next": status_of(page, 3),
                "resume": page.is_visible("[data-run-all-resume]"),
                "button": page.inner_text("[data-send-all-accounts]"),
                "saved": saved(page),
                "text": page.inner_text("[data-run-all-status]"),
            }

        out = drive(go, script={"send": {"1": [{"ok": False, "kind": "signin"}]}})
        self.assertEqual(out["sends"], [2, 1])  # nothing after the paused account
        self.assertEqual(out["row"], "Needs sign-in")
        self.assertEqual(out["next"], "Waiting")
        self.assertTrue(out["resume"])
        self.assertEqual(out["button"], "Send all")
        self.assertEqual(out["saved"]["queue"], [2, 1, 3])
        self.assertEqual(out["saved"]["index"], 1)
        self.assertTrue(out["saved"]["paused"])
        self.assertIn("Ana needs to sign in again", out["text"])

    def test_a_check_problem_pauses_with_its_reason_in_the_row(self):
        def go(page):
            page.click("[data-send-all-accounts]")
            settle(page)
            return status_of(page, 2), sends(page)

        row, order = drive(go, script={"send": {"2": [{"ok": False, "kind": "check"}]}})
        self.assertEqual(row, "Paused: check TikTok")
        self.assertEqual(order, [2])

    def test_resume_starts_from_the_paused_account(self):
        def go(page):
            page.click("[data-send-all-accounts]")
            settle(page)
            tick(page, 5000)
            page.click("[data-run-all-resume]")
            settle(page)
            after_resume = sends(page)
            tick(page, 5000)
            return after_resume, sends(page), page.is_visible("[data-run-all-resume]")

        resumed, final, resume_visible = drive(
            go, script={"send": {"1": [{"ok": False, "kind": "signin"}]}}
        )
        # Ana is tried again at once (no gap), then Cy; Bo is not sent twice.
        self.assertEqual(resumed, [2, 1, 1])
        self.assertEqual(final, [2, 1, 1, 3])
        self.assertFalse(resume_visible)

    def test_a_reload_offers_resume_and_sends_nothing(self):
        def before(page):
            page.evaluate(
                """() => localStorage.setItem("nyroRunAll", JSON.stringify(
                {kind: "send", queue: [2, 1, 3], index: 1, paused: false,
                 savedAt: Date.now() - 60000}))"""
            )

        def go(page):
            tick(page, 60000)
            return {
                "resume": page.is_visible("[data-run-all-resume]"),
                "text": page.inner_text("[data-run-all-status]"),
                "sends": sends(page),
                "lists": page.evaluate("window.listCalls"),
            }

        out = drive(go, before=before)
        self.assertTrue(out["resume"])
        self.assertIn("Ana", out["text"])
        self.assertIn("Cy", out["text"])
        self.assertNotIn("Bo", out["text"])  # already done
        self.assertEqual(out["sends"], [])
        self.assertEqual(out["lists"], [])

    def test_an_old_record_is_dropped(self):
        def before(page):
            page.evaluate(
                """() => localStorage.setItem("nyroRunAll", JSON.stringify(
                {kind: "send", queue: [2, 1, 3], index: 1, paused: true,
                 savedAt: Date.now() - 13 * 3600 * 1000}))"""
            )

        def go(page):
            return page.is_visible("[data-run-all-resume]"), saved(page)

        visible, record = drive(go, before=before)
        self.assertFalse(visible)
        self.assertIsNone(record)

    def test_resume_after_a_reload_goes_on_from_the_saved_place(self):
        def before(page):
            page.evaluate(
                """() => localStorage.setItem("nyroRunAll", JSON.stringify(
                {kind: "send", queue: [2, 1, 3], index: 1, paused: true,
                 savedAt: Date.now() - 1000}))"""
            )

        def go(page):
            page.click("[data-run-all-resume]")
            settle(page)
            tick(page, 5000)
            return sends(page)

        self.assertEqual(drive(go, before=before), [1, 3])

    def test_read_all_reads_every_linked_account_in_order(self):
        def go(page):
            page.uncheck('[data-run-all-pick][value="1"]')  # does not limit a read
            page.click("[data-read-all-accounts]")
            settle(page)
            tick(page, 5000)
            tick(page, 5000)
            calls = page.evaluate("window.readCalls")
            return [c["account"] for c in calls], [c["profile"] for c in calls]

        accounts, profiles = drive(go)
        self.assertEqual(accounts, [2, 1, 3])
        self.assertEqual(profiles, ["b", "", "c"])

    def test_an_account_with_nothing_to_send_is_skipped(self):
        lists = dict(LISTS, **{"1": {"linked": True, "handles": []}})

        def go(page):
            page.click("[data-send-all-accounts]")
            settle(page)
            tick(page, 5000)
            tick(page, 5000)
            return sends(page), status_of(page, 1)

        order, row = drive(go, lists=lists)
        self.assertEqual(order, [2, 3])
        self.assertEqual(row, "Nothing to send")

    def test_rows_show_busy_and_ready_from_status(self):
        status = dict(
            STATUS,
            running=True,
            busy={"kind": "send", "profile": "b"},
            progress={"done": 3, "total": 12},
            warm=[
                {"profile": "", "state": "ready", "problem": "signin", "seq": 1},
                {"profile": "c", "state": "ready", "problem": "", "seq": 2},
            ],
        )

        def go(page):
            seen = {
                "bo": status_of(page, 2),
                "ana": status_of(page, 1),
                "cy": status_of(page, 3),
                "di": status_of(page, 4),
                "ring": page.evaluate(
                    "document.querySelector('[data-account-row=\"2\"] .acct-ring-bar')"
                    ".style.strokeDashoffset"
                ),
            }
            # An older helper has no `busy`: every row just says Nyro is busy.
            page.evaluate(
                "window.statusData = {running: true, scanning: false, can_send: true,"
                " can_scan: true, warm: []}"
            )
            tick(page, 10000)
            seen["old"] = [status_of(page, pk) for pk in (1, 2, 3, 4)]
            # A read names its account too.
            page.evaluate(
                "window.statusData = {running: false, scanning: true,"
                " busy: {kind: 'read', profile: 'c'}, warm: []}"
            )
            tick(page, 10000)
            seen["read"] = [status_of(page, pk) for pk in (1, 3)]
            return seen

        seen = drive(go, status=status)
        self.assertEqual(seen["bo"], "Sending 3 of 12")
        self.assertEqual(seen["ring"], "75")
        self.assertEqual(seen["ana"], "Needs sign-in")
        self.assertEqual(seen["cy"], "Ready")
        self.assertEqual(seen["di"], "Not connected")
        self.assertEqual(seen["old"], ["Nyro is busy"] * 4)
        self.assertEqual(seen["read"], ["Ready", "Reading"])

    def test_live_region_announces_account_boundaries(self):
        def go(page):
            page.click("[data-send-all-accounts]")
            settle(page)
            for _ in range(3):
                tick(page, 5000)
            tick(page, 30000)  # many polls: none of them announces anything
            return page.evaluate("window.announced")

        self.assertEqual(
            drive(go),
            [
                "Sending to Bo",
                "Finished Bo",
                "Sending to Ana",
                "Finished Ana",
                "Sending to Cy",
                "All done",
            ],
        )

    def test_the_live_region_announces_a_pause(self):
        def go(page):
            page.click("[data-send-all-accounts]")
            settle(page)
            return page.evaluate("window.announced")

        said = drive(go, script={"send": {"2": [{"ok": False, "kind": "signin"}]}})
        self.assertEqual(said, ["Sending to Bo", "Paused: Bo needs to sign in again"])

    def test_a_busy_answer_retries_three_times_then_pauses(self):
        busy = {"ok": False, "kind": "busy"}

        def go(page):
            page.click("[data-send-all-accounts]")
            settle(page)
            counts = [len(sends(page))]
            tick(page, 9999)
            counts.append(len(sends(page)))
            tick(page, 1)
            counts.append(len(sends(page)))
            tick(page, 10000)
            counts.append(len(sends(page)))
            tick(page, 10000)
            counts.append(len(sends(page)))
            tick(page, 60000)
            counts.append(len(sends(page)))
            return (
                counts,
                sends(page),
                status_of(page, 2),
                page.is_visible("[data-run-all-resume]"),
            )

        counts, order, row, resume = drive(
            go, script={"send": {"2": [busy, busy, busy, busy]}}
        )
        # The first try plus three more, ten seconds apart, all for the same account.
        self.assertEqual(counts, [1, 1, 2, 3, 4, 4])
        self.assertEqual(order, [2, 2, 2, 2])
        self.assertEqual(row, "Paused: Nyro is busy")
        self.assertTrue(resume)

    def test_a_busy_answer_that_clears_carries_on(self):
        def go(page):
            page.click("[data-send-all-accounts]")
            settle(page)
            tick(page, 10000)
            tick(page, 5000)
            tick(page, 5000)
            return sends(page)

        order = drive(go, script={"send": {"2": [{"ok": False, "kind": "busy"}]}})
        self.assertEqual(order, [2, 2, 1, 3])

    def test_stop_all_ends_the_list(self):
        def go(page):
            page.evaluate("window.hold = 2")
            page.click("[data-send-all-accounts]")
            settle(page)
            seen = {
                "label": page.inner_text("[data-send-all-accounts]"),
                "read_disabled": page.is_disabled("[data-read-all-accounts]"),
                "pick_disabled": page.is_disabled('[data-run-all-pick][value="1"]'),
                "saved": saved(page) is not None,
            }
            page.click("[data-send-all-accounts]")
            settle(page)
            page.evaluate("window.release({ok: false, kind: 'stopped'})")
            tick(page, 60000)
            seen.update(
                label_after=page.inner_text("[data-send-all-accounts]"),
                stops=page.evaluate("window.stops"),
                sends=sends(page),
                saved_after=saved(page),
                resume=page.is_visible("[data-run-all-resume]"),
                read_disabled_after=page.is_disabled("[data-read-all-accounts]"),
            )
            return seen

        seen = drive(go)
        self.assertEqual(seen["label"], "Stop all")
        self.assertTrue(seen["read_disabled"])
        self.assertTrue(seen["pick_disabled"])
        self.assertTrue(seen["saved"])
        self.assertEqual(seen["label_after"], "Send all")
        self.assertEqual(seen["stops"], [{"method": "POST", "auth": "Bearer tok"}])
        self.assertEqual(seen["sends"], [2])
        self.assertIsNone(seen["saved_after"])
        self.assertFalse(seen["resume"])
        self.assertFalse(seen["read_disabled_after"])

    def test_a_helper_that_cannot_send_starts_nothing(self):
        def go(page):
            page.click("[data-send-all-accounts]")
            settle(page)
            return sends(page), page.inner_text("[data-run-all-status]")

        order, text = drive(go, status=dict(STATUS, can_send=False))
        self.assertEqual(order, [])
        self.assertIn("Update", text)

    def test_no_saved_token_starts_nothing(self):
        def go(page):
            page.evaluate("localStorage.removeItem('laptopHelperToken')")
            page.click("[data-send-all-accounts]")
            settle(page)
            return sends(page), page.inner_text("[data-run-all-status]")

        order, text = drive(go)
        self.assertEqual(order, [])
        self.assertIn("not connected", text)

    def test_a_swap_of_the_page_repaints_rows_from_the_run(self):
        def go(page):
            page.evaluate("window.hold = 2")
            page.click("[data-send-all-accounts]")
            settle(page)
            # The page body is replaced by a fresh copy, as an account switch does.
            page.evaluate(
                """() => {
                  const body = document.body;
                  const fresh = document.createElement("div");
                  fresh.innerHTML = body.innerHTML;
                  body.replaceChildren(...fresh.childNodes);
                  document.dispatchEvent(new Event("htmx:afterSwap", {bubbles: true}));
                }"""
            )
            settle(page)
            return {
                "bo": status_of(page, 2),
                "ana": status_of(page, 1),
                "label": page.inner_text("[data-send-all-accounts]"),
                "ticked": page.is_disabled('[data-run-all-pick][value="3"]'),
            }

        out = drive(go)
        self.assertEqual(out["bo"], "Sending")
        self.assertEqual(out["ana"], "Waiting")
        self.assertEqual(out["label"], "Stop all")
        self.assertTrue(out["ticked"])

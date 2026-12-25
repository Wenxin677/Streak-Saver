"""The "run all accounts" list in assets/js/run-all.js, driven in a real Chromium.
The per-account senders, the helper and the site are stubs (fetch is replaced and
the clock is fake), so the 5 second gap and the 10 second retry are exact.
The list runs in the order the accounts are shown on the page (their own order)."""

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
    'data-profile="b" data-linked="1" data-send-list="/streaks/send-list/0/" '
    'data-sends="/inbox/sends/" data-csrf="t"></div>'
    '<p aria-live="polite" data-run-all-live></p>'
    '<main id="main"><ul>'
    + "".join(row(*r) for r in ROWS)
    + "</ul>"
    + "<div data-run-all><fieldset><legend>Send all to</legend>"
    + "".join(pick(*a) for a in ACCOUNTS)
    + "</fieldset>"
    + '<button type="button" data-send-all-accounts>Send all</button>'
    + '<button type="button" data-read-all-accounts>Read all</button>'
    + '<button type="button" data-run-all-resume hidden>Resume</button>'
    + "<p data-run-all-status hidden><span data-run-all-status-text></span> "
    + '<a href="/inbox/connection/" data-run-all-signin hidden>Sign in</a></p>'
    + "</div></main>"
)

FAKE = """
(cfg) => {
  window.sendCalls = []; window.readCalls = []; window.stops = [];
  window.announced = []; window.listCalls = [];
  window.script = cfg.script;
  window.hold = null; window.release = null;
  window.holds = {}; window.releases = {}; window.holdRead = null;
  window.stopBodies = [];
  window.statusData = cfg.status;
  const next = (kind, pk) => {
    const q = (window.script[kind] || {})[pk];
    return q && q.length ? q.shift() : { ok: true, kind: "", sent: 1, failed: 0 };
  };
  window.nyroSendFor = (a) => {
    window.sendCalls.push({ account: a.account, profile: a.profile,
      handles: a.handles, emoji: a.emoji, together: a.together, at: Date.now() });
    if (window.hold === a.account) return new Promise((r) => { window.release = r; });
    if (window.holds[a.account]) {
      return new Promise((r) => { window.releases[a.account] = r; });
    }
    return Promise.resolve(next("send", a.account));
  };
  window.nyroReadFor = (a) => {
    window.readCalls.push({ account: a.account, profile: a.profile, at: Date.now() });
    if (window.holdRead === a.account) return new Promise(() => {});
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
        window.stopBodies.push(opts.body || null);
        status = 202;
      }
    } else {
      const m = url.match(/send-list\\/(\\d+)\\//);
      window.listCalls.push(url);
      const info = cfg.lists[m[1]];
      if (!info) status = 404;
      else data = { account: +m[1], profile: info.profile, label: "",
                    linked: info.linked,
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
    "1": {"linked": True, "profile": "", "handles": ["@a1", "@a2"]},
    "2": {"linked": True, "profile": "b", "handles": ["@b1"]},
    "3": {"linked": True, "profile": "c", "handles": ["@c1"]},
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
        # The order shown on the page (the accounts' own order), whoever is in use.
        self.assertEqual(seen[0], [1])
        self.assertEqual(seen[1], "Stop all")
        self.assertEqual(seen[2], [1])
        self.assertEqual(seen[3], [1, 2])
        self.assertEqual(seen[4], [1, 2, 3])
        self.assertEqual(seen[5], [5000, 5000])
        self.assertEqual(seen[6], ["@a1", "@a2"])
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
                "row": status_of(page, 2),
                "next": status_of(page, 3),
                "resume": page.is_visible("[data-run-all-resume]"),
                "button": page.inner_text("[data-send-all-accounts]"),
                "saved": saved(page),
                "text": page.inner_text("[data-run-all-status]"),
                "signin": page.is_visible("[data-run-all-signin]"),
                "row_class": page.get_attribute('[data-account-row="2"]', "class"),
            }

        out = drive(go, script={"send": {"2": [{"ok": False, "kind": "signin"}]}})
        self.assertEqual(out["sends"], [1, 2])  # nothing after the paused account
        self.assertEqual(out["row"], "Needs sign-in")
        self.assertEqual(out["next"], "Waiting")
        self.assertTrue(out["resume"])
        self.assertEqual(out["button"], "Send all")
        self.assertEqual(out["saved"]["queue"], [1, 2, 3])
        self.assertEqual(out["saved"]["index"], 1)
        self.assertTrue(out["saved"]["paused"])
        self.assertIn("Bo needs to sign in again", out["text"])
        # A sign-in pause offers the way to sign in, and the row is marked.
        self.assertTrue(out["signin"])
        self.assertIn("is-warn", out["row_class"])

    def test_a_check_problem_pauses_with_its_reason_in_the_row(self):
        def go(page):
            page.click("[data-send-all-accounts]")
            settle(page)
            return status_of(page, 1), sends(page)

        row, order = drive(go, script={"send": {"1": [{"ok": False, "kind": "check"}]}})
        self.assertEqual(row, "Paused: check TikTok")
        self.assertEqual(order, [1])

    def test_a_failed_send_pauses_and_says_what_nyro_reported(self):
        def go(page):
            page.click("[data-send-all-accounts]")
            settle(page)
            return page.inner_text("[data-run-all-status]")

        why = "Stopped after 5 tries in a row failed."
        script = {"send": {"1": [{"ok": False, "kind": "error", "why": why}]}}
        self.assertIn(
            "Ana did not finish: Stopped after 5 tries in a row failed. Press Resume",
            drive(go, script=script),
        )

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
            go, script={"send": {"2": [{"ok": False, "kind": "signin"}]}}
        )
        # Bo is tried again at once (no gap), then Cy; Ana is not sent twice.
        self.assertEqual(resumed, [1, 2, 2])
        self.assertEqual(final, [1, 2, 2, 3])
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
        self.assertEqual(accounts, [1, 2, 3])
        self.assertEqual(profiles, ["", "b", "c"])

    def test_an_account_with_nothing_to_send_is_skipped(self):
        lists = dict(LISTS, **{"1": {"linked": True, "profile": "", "handles": []}})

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
                "Sending to Ana",
                "Finished Ana",
                "Sending to Bo",
                "Finished Bo",
                "Sending to Cy",
                "All done",
            ],
        )

    def test_the_live_region_announces_a_pause(self):
        def go(page):
            page.click("[data-send-all-accounts]")
            settle(page)
            return page.evaluate("window.announced")

        said = drive(go, script={"send": {"1": [{"ok": False, "kind": "signin"}]}})
        self.assertEqual(said, ["Sending to Ana", "Paused: Ana needs to sign in again"])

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
                status_of(page, 1),
                page.is_visible("[data-run-all-resume]"),
                page.evaluate("window.announced"),
            )

        counts, order, row, resume, said = drive(
            go, script={"send": {"1": [busy, busy, busy, busy]}}
        )
        # The first try plus three more, ten seconds apart, all for the same account.
        self.assertEqual(counts, [1, 1, 2, 3, 4, 4])
        self.assertEqual(order, [1, 1, 1, 1])
        # Each wait is announced, not only shown.
        self.assertEqual(
            said.count("Nyro is busy. Trying Ana again in a few seconds."), 3
        )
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

        order = drive(go, script={"send": {"1": [{"ok": False, "kind": "busy"}]}})
        self.assertEqual(order, [1, 1, 2, 3])

    def test_each_busy_retry_reads_the_list_again(self):
        busy = {"ok": False, "kind": "busy"}

        def go(page):
            page.click("[data-send-all-accounts]")
            settle(page)
            first = len([u for u in page.evaluate("window.listCalls") if "/1/" in u])
            tick(page, 10000)
            second = len([u for u in page.evaluate("window.listCalls") if "/1/" in u])
            return (
                first,
                second,
                [c["handles"] for c in page.evaluate("window.sendCalls")],
            )

        first, second, handles = drive(go, script={"send": {"1": [busy]}})
        self.assertEqual((first, second), (1, 2))
        self.assertEqual(len(handles), 2)

    def test_stop_all_ends_the_list(self):
        def go(page):
            page.evaluate("window.hold = 1")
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
        self.assertEqual(seen["sends"], [1])
        self.assertIsNone(seen["saved_after"])
        self.assertFalse(seen["resume"])
        self.assertFalse(seen["read_disabled_after"])

    def test_a_helper_that_cannot_send_starts_nothing(self):
        def go(page):
            page.click("[data-send-all-accounts]")
            settle(page)
            return (
                sends(page),
                page.inner_text("[data-run-all-status]"),
                page.evaluate("window.announced"),
            )

        order, text, said = drive(go, status=dict(STATUS, can_send=False))
        self.assertEqual(order, [])
        self.assertIn("Update", text)
        self.assertEqual(said, [text])  # a refused start is announced, not only shown

    def test_no_saved_token_starts_nothing(self):
        def go(page):
            page.evaluate("localStorage.removeItem('laptopHelperToken')")
            page.click("[data-send-all-accounts]")
            settle(page)
            return (
                sends(page),
                page.inner_text("[data-run-all-status]"),
                page.evaluate("window.announced"),
            )

        order, text, said = drive(go)
        self.assertEqual(order, [])
        self.assertIn("not connected", text)
        self.assertEqual(said, [text])

    def test_a_swap_of_the_page_repaints_rows_from_the_run(self):
        def go(page):
            page.evaluate("window.hold = 1")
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
        self.assertEqual(out["ana"], "Sending")
        self.assertEqual(out["bo"], "Waiting")
        self.assertEqual(out["label"], "Stop all")
        self.assertTrue(out["ticked"])


# What the page looks like when the account on screen has no Send now button and no
# list controls (the Streaks tab, or an account that is not linked): only the page
# frame is left, which is where the list's addresses and the live region live.
BARE_MAIN = """() => {
  const main = document.getElementById("main");
  const fresh = document.createElement("main");
  fresh.id = "main";
  fresh.textContent = "Another page";
  main.replaceWith(fresh);
  document.dispatchEvent(new Event("htmx:afterSwap", {bubbles: true}));
  document.dispatchEvent(new Event("htmx:afterSettle", {bubbles: true}));
}"""


class ListOnAnyPageTests(SimpleTestCase):
    """The list goes on when #main no longer has the dashboard controls."""

    def test_the_list_goes_on_when_the_page_has_no_controls_mid_list(self):
        def go(page):
            page.evaluate("window.hold = 1")
            page.click("[data-send-all-accounts]")
            settle(page)
            page.evaluate(BARE_MAIN)  # the owner clicked another tab
            settle(page)
            page.evaluate("window.release({ok: true, kind: '', sent: 2, failed: 0})")
            settle(page)
            tick(page, 5000)
            tick(page, 5000)
            return {
                "sends": sends(page),
                "lists": page.evaluate("window.listCalls"),
                "state": page.evaluate("window.nyroRunAll.state()"),
                "saved": saved(page),
            }

        out = drive(go)
        self.assertEqual(out["sends"], [1, 2, 3])
        self.assertEqual(
            out["lists"],
            [f"/streaks/send-list/{pk}/" for pk in (1, 2, 3)],
        )
        self.assertFalse(out["state"]["paused"])
        self.assertTrue(out["state"]["finished"])
        self.assertIsNone(out["saved"])

    def test_the_list_goes_on_after_a_switch_to_an_account_that_is_not_linked(self):
        def go(page):
            page.evaluate("window.hold = 1")
            page.click("[data-send-all-accounts]")
            settle(page)
            # An inline switch to the account that is not linked (4): #autoread says
            # so and #main is a page without a Send now button.
            page.evaluate(
                """() => {
                  const root = document.getElementById("autoread");
                  root.dataset.account = "4";
                  root.dataset.profile = "d";
                  root.dataset.linked = "";
                  window.dispatchEvent(new CustomEvent("nyro:account-changed"));
                }"""
            )
            page.evaluate(BARE_MAIN)
            page.evaluate("window.release({ok: true, kind: '', sent: 2, failed: 0})")
            settle(page)
            tick(page, 5000)
            tick(page, 5000)
            return sends(page), page.evaluate("window.nyroRunAll.state()")

        order, state = drive(go)
        self.assertEqual(order, [1, 2, 3])
        self.assertFalse(state["paused"])
        self.assertTrue(state["finished"])

    def test_the_announcements_survive_a_swap_of_main(self):
        def go(page):
            page.evaluate("window.hold = 1")
            page.click("[data-send-all-accounts]")
            settle(page)
            page.evaluate(BARE_MAIN)
            page.evaluate("window.release({ok: true, kind: '', sent: 2, failed: 0})")
            settle(page)
            return page.evaluate("window.announced")

        self.assertEqual(drive(go), ["Sending to Ana", "Finished Ana"])


class ServerAnswerTests(SimpleTestCase):
    def test_a_profile_that_differs_from_the_sites_pauses_instead_of_sending(self):
        # The page's checkbox says "b" for Bo; the site says Bo is now "zz".
        lists = dict(LISTS, **{"2": dict(LISTS["2"], profile="zz")})

        def go(page):
            page.click("[data-send-all-accounts]")
            settle(page)
            tick(page, 5000)
            tick(page, 60000)
            return {
                "sends": sends(page),
                "row": status_of(page, 2),
                "text": page.inner_text("[data-run-all-status]"),
                "said": page.evaluate("window.announced"),
            }

        out = drive(go, lists=lists)
        self.assertEqual(out["sends"], [1])  # Bo is never sent to
        self.assertEqual(out["row"], "Paused: reload the page")
        self.assertIn("Reload this page", out["text"])
        self.assertIn("Paused: ", out["said"][-1])

    def test_a_read_uses_the_profile_of_the_site_and_checks_it_too(self):
        lists = dict(LISTS, **{"1": dict(LISTS["1"], profile="other")})

        def go(page):
            page.click("[data-read-all-accounts]")
            settle(page)
            tick(page, 5000)
            return reads(page), status_of(page, 1)

        order, row = drive(go, lists=lists)
        self.assertEqual(order, [])
        self.assertEqual(row, "Paused: reload the page")

    def test_the_send_is_made_with_the_profile_the_site_gave(self):
        def go(page):
            page.click("[data-send-all-accounts]")
            settle(page)
            return page.evaluate("window.sendCalls[0]")

        call = drive(go)
        self.assertEqual((call["account"], call["profile"]), (1, ""))


class PausedAndSavedTests(SimpleTestCase):
    def test_ticking_while_paused_snaps_back_and_is_not_remembered(self):
        def go(page):
            page.uncheck('[data-run-all-pick][value="3"]')
            page.click("[data-send-all-accounts]")
            settle(page)
            tick(page, 5000)
            tick(page, 5000)  # Bo is paused (sign-in)
            seen = {"paused": page.is_visible("[data-run-all-resume]")}
            page.click('[data-run-all-pick][value="3"]', force=True)
            page.click('[data-run-all-pick][value="1"]', force=True)
            seen["three"] = page.is_checked('[data-run-all-pick][value="3"]')
            seen["one"] = page.is_checked('[data-run-all-pick][value="1"]')
            page.click("[data-run-all-resume]")
            settle(page)
            tick(page, 5000)
            seen["sends"] = sends(page)
            seen["after"] = [
                page.is_checked(f'[data-run-all-pick][value="{pk}"]')
                for pk in (1, 2, 3)
            ]
            return seen

        seen = drive(go, script={"send": {"2": [{"ok": False, "kind": "signin"}]}})
        self.assertTrue(seen["paused"])
        self.assertFalse(seen["three"])  # not in the list: stays unticked
        self.assertTrue(seen["one"])  # in the list: stays ticked
        self.assertEqual(seen["sends"], [1, 2, 2])
        # The owner's own choice from before the run is still what the boxes show.
        self.assertEqual(seen["after"], [True, True, False])

    def test_a_saved_list_on_a_page_without_accounts_says_how_to_resume(self):
        def before(page):
            page.evaluate(
                """() => {
                  localStorage.setItem("nyroRunAll", JSON.stringify(
                    {kind: "read", queue: [1, 2], index: 0, paused: true,
                     savedAt: Date.now() - 1000}));
                  document.querySelectorAll("[data-run-all-pick]")
                    .forEach((b) => b.remove());
                }"""
            )

        def go(page):
            return page.text_content("[data-run-all-status-text]"), saved(page)

        text, record = drive(go, before=before)
        self.assertIn("Read all", text)
        self.assertIn("Resume", text)
        self.assertIsNotNone(record)  # kept for the dashboard

    def test_the_age_is_checked_again_when_resume_is_pressed(self):
        def before(page):
            page.evaluate(
                """() => localStorage.setItem("nyroRunAll", JSON.stringify(
                {kind: "send", queue: [1, 2, 3], index: 1, paused: true,
                 savedAt: Date.now() - 1000}))"""
            )

        def go(page):
            settle(page)
            page.clock.fast_forward(13 * 3600 * 1000)  # the page stayed open overnight
            settle(page)
            page.click("[data-run-all-resume]")
            settle(page)
            return (
                sends(page),
                page.text_content("[data-run-all-status-text]"),
                saved(page),
                page.evaluate("window.announced")[-1],
            )

        order, text, record, said = drive(go, before=before)
        self.assertEqual(order, [])
        self.assertIn("12 hours", text)
        self.assertIsNone(record)
        self.assertEqual(said, text)


class ControlsTests(SimpleTestCase):
    def test_read_all_keeps_focus_when_it_waits(self):
        def go(page):
            page.evaluate("window.hold = 1")
            page.focus("[data-read-all-accounts]")
            page.keyboard.press("Enter")
            settle(page)
            seen = page.evaluate(
                """() => ({
                  focused: document.activeElement
                    .hasAttribute("data-read-all-accounts"),
                  aria: document.activeElement.getAttribute("aria-disabled"),
                  disabled: document.activeElement.disabled,
                })"""
            )
            before = len(page.evaluate("window.readCalls"))
            page.keyboard.press("Enter")  # a press while it runs does nothing
            settle(page)
            seen["extra"] = len(page.evaluate("window.readCalls")) - before
            return seen

        seen = drive(go)
        self.assertTrue(seen["focused"])
        self.assertEqual(seen["aria"], "true")
        self.assertFalse(seen["disabled"])
        self.assertEqual(seen["extra"], 0)

    def test_send_all_and_read_all_wait_while_the_helper_is_busy_and_say_why(self):
        busy = dict(STATUS, running=True, busy={"kind": "send", "profile": "b"})

        def go(page):
            seen = {
                "send": page.get_attribute("[data-send-all-accounts]", "aria-disabled"),
                "read": page.get_attribute("[data-read-all-accounts]", "aria-disabled"),
                "text": page.inner_text("[data-run-all-status]"),
            }
            page.click("[data-send-all-accounts]", force=True)  # pressed anyway
            settle(page)
            seen["sends"] = sends(page)
            # The helper is free again: the next look enables them.
            page.evaluate("window.statusData = %s" % json.dumps(STATUS))
            tick(page, 10000)
            seen["after"] = page.get_attribute(
                "[data-send-all-accounts]", "aria-disabled"
            )
            seen["after_text"] = page.is_visible("[data-run-all-status]")
            return seen

        seen = drive(go, status=busy)
        self.assertEqual((seen["send"], seen["read"]), ("true", "true"))
        self.assertIn("busy", seen["text"])
        self.assertEqual(seen["sends"], [])
        self.assertIsNone(seen["after"])
        self.assertFalse(seen["after_text"])

    def test_the_rows_look_again_when_a_run_changes(self):
        def go(page):
            seen = {"before": status_of(page, 2)}
            page.evaluate(
                """() => {
                  window.statusData = {running: true, scanning: false, can_send: true,
                    busy: {kind: "send", profile: "b"}, progress: {done: 2, total: 8},
                    warm: []};
                  window.dispatchEvent(new CustomEvent("nyro:run-changed",
                    {detail: {kind: "send", state: "progress"}}));
                }"""
            )
            settle(page)  # no clock tick: the event, not the 10 s timer, did it
            seen["after"] = status_of(page, 2)
            return seen

        seen = drive(go)
        self.assertEqual(seen["before"], "Ready")
        self.assertEqual(seen["after"], "Sending 2 of 8")

    def test_the_rings_show_only_while_sending_reading_or_finished(self):
        def go(page):
            def ring(pk):
                return page.get_attribute(
                    f'[data-account-row="{pk}"] [data-account-ring]', "class"
                )

            seen = {"idle": ring(1)}
            page.evaluate("window.hold = 1")
            page.click("[data-send-all-accounts]")
            settle(page)
            seen["sending"] = ring(1)
            seen["waiting"] = ring(2)
            page.evaluate("window.release({ok: true, kind: '', sent: 2, failed: 0})")
            settle(page)
            seen["finished"] = ring(1)
            return seen

        seen = drive(go)
        self.assertNotIn("is-on", seen["idle"] or "")
        self.assertIn("is-on", seen["sending"])
        self.assertIn("is-spin", seen["sending"])
        self.assertNotIn("is-on", seen["waiting"] or "")
        self.assertIn("is-on", seen["finished"])
        self.assertIn("is-done", seen["finished"])


# ---- two accounts at once ---------------------------------------------------

TOGETHER_STATUS = {
    **STATUS,
    "version": 37,
    "can_send_together": True,
    "max_together": 2,
    "runs": [],
}
HOLD_ALL = "() => { window.holds = {1: true, 2: true, 3: true}; }"


def release(page, pk, result=None):
    page.evaluate(
        "([pk, r]) => window.releases[pk](r)",
        [pk, result or {"ok": True, "kind": "", "sent": 1, "failed": 0}],
    )
    settle(page)


def start_held(page):
    page.evaluate(HOLD_ALL)
    page.click("[data-send-all-accounts]")
    settle(page)


class TogetherTests(SimpleTestCase):
    def test_send_all_together_starts_two_accounts_with_a_gap(self):
        def go(page):
            start_held(page)
            seen = [sends(page)]
            tick(page, 4999)
            seen.append(sends(page))
            tick(page, 1)
            seen.append(sends(page))
            tick(page, 30000)  # both still running: a third never starts
            seen.append(sends(page))
            calls = page.evaluate("window.sendCalls")
            seen.append(calls[1]["at"] - calls[0]["at"])
            seen.append([c["together"] for c in calls])
            seen.append([status_of(page, 1), status_of(page, 2), status_of(page, 3)])
            return seen

        seen = drive(go, status=TOGETHER_STATUS)
        self.assertEqual(seen[0], [1])
        self.assertEqual(seen[1], [1])
        self.assertEqual(seen[2], [1, 2])
        self.assertEqual(seen[3], [1, 2])
        self.assertEqual(seen[4], 5000)
        self.assertEqual(seen[5], [True, True])
        self.assertEqual(seen[6], ["Sending", "Sending", "Waiting"])

    def test_a_third_account_waits_for_a_free_slot(self):
        def go(page):
            start_held(page)
            tick(page, 5000)
            release(page, 2)  # the second one ends first: its slot is taken next
            tick(page, 4999)
            before = sends(page)
            tick(page, 1)
            after = sends(page)
            release(page, 1)
            release(page, 3)
            tick(page, 5000)
            return before, after, page.inner_text("[data-run-all-status]"), saved(page)

        before, after, text, record = drive(go, status=TOGETHER_STATUS)
        self.assertEqual(before, [1, 2])
        self.assertEqual(after, [1, 2, 3])
        self.assertEqual(text, "All done")
        self.assertIsNone(record)

    def test_the_off_switch_keeps_one_after_the_other(self):
        def before(page):
            page.evaluate("localStorage.setItem('nyroRunTogether', 'off')")

        def go(page):
            page.evaluate("() => { window.holds = {1: true}; }")
            page.click("[data-send-all-accounts]")
            settle(page)
            tick(page, 30000)
            held = sends(page)
            release(page, 1)
            tick(page, 5000)
            return (
                held,
                sends(page),
                [c["together"] for c in page.evaluate("window.sendCalls")],
            )

        held, after, flags = drive(go, status=TOGETHER_STATUS, before=before)
        self.assertEqual(held, [1])
        self.assertEqual(after[:2], [1, 2])
        self.assertEqual(flags, [False] * len(flags))

    def test_a_helper_without_can_send_together_runs_one_after_the_other(self):
        def go(page):
            page.evaluate("() => { window.holds = {1: true}; }")
            page.click("[data-send-all-accounts]")
            settle(page)
            tick(page, 30000)
            held = sends(page)
            release(page, 1)
            tick(page, 5000)
            return (
                held,
                sends(page),
                [c["together"] for c in page.evaluate("window.sendCalls")],
            )

        older = {
            **STATUS,
            "runs": [],
        }  # has runs, but does not say it can send together
        held, after, flags = drive(go, status=older)
        self.assertEqual(held, [1])
        self.assertEqual(after[:2], [1, 2])
        self.assertEqual(flags, [False] * len(flags))

    def test_a_together_pause_keeps_what_nyro_reported(self):
        def go(page):
            start_held(page)
            release(page, 1, {"ok": False, "kind": "error", "why": "No browser"})
            tick(page, 5000)
            return page.inner_text("[data-run-all-status]")

        self.assertIn(
            "Ana did not finish: No browser. Press Resume",
            drive(go, status=TOGETHER_STATUS),
        )

    def test_a_pause_lets_the_other_account_finish_then_pauses(self):
        def go(page):
            start_held(page)
            tick(page, 5000)
            release(page, 1, {"ok": False, "kind": "signin"})
            tick(page, 10000)
            mid = {
                "sends": sends(page),
                "button": page.inner_text("[data-send-all-accounts]"),
                "resume": page.is_visible("[data-run-all-resume]"),
            }
            release(page, 2)
            tick(page, 10000)
            return mid, {
                "sends": sends(page),
                "button": page.inner_text("[data-send-all-accounts]"),
                "resume": page.is_visible("[data-run-all-resume]"),
                "row1": status_of(page, 1),
                "row2": status_of(page, 2),
                "row3": status_of(page, 3),
                "saved": saved(page),
                "text": page.inner_text("[data-run-all-status]"),
            }

        mid, end = drive(go, status=TOGETHER_STATUS)
        # Nothing new starts, and the list is not paused while Bo still sends.
        self.assertEqual(mid["sends"], [1, 2])
        self.assertEqual(mid["button"], "Stop all")
        self.assertFalse(mid["resume"])
        self.assertEqual(end["sends"], [1, 2])
        self.assertEqual(end["button"], "Send all")
        self.assertTrue(end["resume"])
        self.assertEqual(end["row1"], "Needs sign-in")
        self.assertEqual(end["row2"], "Sent")
        self.assertEqual(end["row3"], "Waiting")
        self.assertEqual(end["saved"]["index"], 0)
        self.assertTrue(end["saved"]["paused"])
        self.assertIn("Ana needs to sign in again", end["text"])

    def test_an_account_whose_list_arrives_after_a_pause_is_left_for_resume(self):
        def go(page):
            page.evaluate("() => { window.holds = {1: true, 2: true, 3: true}; }")
            # Hold Bo's list so it is still on its way when Ana asks for the pause.
            page.evaluate(
                """() => {
                  const f = window.fetch;
                  window.fetch = (u, o) => {
                    if (/send-list\\/2\\//.test(u)) {
                      return new Promise((res) => {
                        window.openList = () => res(f(u, o));
                      });
                    }
                    return f(u, o);
                  };
                }"""
            )
            page.click("[data-send-all-accounts]")
            settle(page)
            tick(page, 5000)  # Bo is lined up, its list is pending
            release(page, 1, {"ok": False, "kind": "signin"})
            page.evaluate("window.openList()")
            tick(page, 10000)
            return {
                "sends": sends(page),
                "resume": page.is_visible("[data-run-all-resume]"),
                "row2": status_of(page, 2),
                "saved": saved(page),
            }

        out = drive(go, status=TOGETHER_STATUS)
        self.assertEqual(out["sends"], [1])
        self.assertTrue(out["resume"])
        self.assertEqual(out["row2"], "Waiting")
        self.assertEqual(out["saved"]["index"], 0)
        self.assertNotIn("2", out["saved"].get("done", {}))

    def test_stop_all_stops_both_with_one_stop(self):
        def go(page):
            start_held(page)
            tick(page, 5000)
            page.click("[data-send-all-accounts]")  # reads "Stop all"
            settle(page)
            out = {
                "stops": page.evaluate("window.stops"),
                "bodies": page.evaluate("window.stopBodies"),
                "button": page.inner_text("[data-send-all-accounts]"),
                "text": page.inner_text("[data-run-all-status]"),
            }
            release(page, 1, {"ok": False, "kind": "stopped"})
            release(page, 2, {"ok": False, "kind": "stopped"})
            tick(page, 30000)
            out["sends"] = sends(page)
            out["saved"] = saved(page)
            return out

        out = drive(go, status=TOGETHER_STATUS)
        self.assertEqual(len(out["stops"]), 1)
        self.assertEqual(out["stops"][0]["method"], "POST")
        self.assertEqual(out["bodies"], [None])  # no profile: stops every run
        self.assertEqual(out["button"], "Send all")
        self.assertEqual(out["text"], "Stopped")
        self.assertEqual(out["sends"], [1, 2])
        self.assertIsNone(out["saved"])

    def test_rows_show_progress_per_account_from_runs(self):
        def entry(i, profile, progress):
            return {
                "id": i,
                "profile": profile,
                "kind": "send",
                "together": True,
                "state": "running",
                "progress": progress,
                "last": None,
            }

        status = {
            **TOGETHER_STATUS,
            "running": True,
            "busy": {"kind": "send", "profile": ""},
            "progress": {"done": 1, "total": 2},
            "runs": [
                entry(1, "", {"done": 1, "total": 2}),
                entry(2, "b", {"done": 3, "total": 4}),
            ],
        }

        def go(page):
            return [
                status_of(page, 1),
                status_of(page, 2),
                status_of(page, 3),
                page.get_attribute('[data-account-row="2"] .acct-ring-bar', "style"),
            ]

        one, two, three, bar = drive(go, status=status)
        self.assertEqual(one, "Sending 1 of 2")
        self.assertEqual(two, "Sending 3 of 4")
        self.assertEqual(three, "Ready")
        self.assertIn("25", bar)  # the ring of Bo is three quarters full

    def test_resume_after_an_out_of_order_finish_skips_the_finished_account(self):
        def before(page):
            page.evaluate(
                """() => localStorage.setItem("nyroRunAll", JSON.stringify(
                {kind: "send", queue: [1, 2, 3], index: 0, paused: true,
                 savedAt: Date.now() - 60000}))"""
            )

        def go(page):
            page.click("[data-run-all-resume]")
            settle(page)
            tick(page, 5000)
            tick(page, 5000)
            return (
                sends(page),
                status_of(page, 2),
                page.inner_text("[data-run-all-status]"),
            )

        lists = {**LISTS, "2": {"linked": True, "profile": "b", "handles": []}}
        order, row2, text = drive(
            go, status=TOGETHER_STATUS, lists=lists, before=before
        )
        # Bo finished before the pause: its list is empty now, so it is skipped.
        self.assertEqual(order, [1, 3])
        self.assertEqual(row2, "Nothing to send")
        self.assertEqual(text, "All done")

    def test_read_all_stays_one_after_the_other(self):
        def go(page):
            page.evaluate("() => { window.holdRead = 1; }")
            page.click("[data-read-all-accounts]")
            settle(page)
            tick(page, 30000)
            return reads(page), sends(page)

        read, sent = drive(go, status=TOGETHER_STATUS)
        self.assertEqual(read, [1])  # Bo is not read while Ana is
        self.assertEqual(sent, [])

"""The no-reload account switch (assets/js/account-switch.js) and the per-account
read and send functions (nyroReadFor in autoread.js, nyroSendFor in send-all.js),
driven in a real Chromium against a fake helper and a fake site (fetch or the
network is replaced; nothing leaves the page). Time is a fake clock where polls
run."""

import json
from contextlib import suppress
from pathlib import Path
from unittest import SkipTest

from django.test import SimpleTestCase

from streaks.tests.test_missing_popup import launch

JS = Path(__file__).resolve().parents[2] / "assets/js"
HELPER = "http://127.0.0.1:18765"


def chromium(pw):
    try:
        return launch(pw)
    except Exception as exc:  # noqa: BLE001
        raise SkipTest(f"no Chromium: {type(exc).__name__}") from exc


# ---- the switch -------------------------------------------------------------


def switch_page(who, pk=1, seg=False):
    """A page as the site draws it: the frame (tabs, #autoread, the live region) and
    #main with the account in use (a row in the Accounts box, or a Streaks tab)."""
    if seg:
        current = (
            '<nav class="acct-seg"><button type="button" aria-current="true" '
            f'aria-disabled="true">{who}</button></nav>'
        )
    else:
        current = (
            f'<ul><li data-account-row="{pk}">'
            f'<div aria-current="true">{who}</div></li></ul>'
        )
    return f"""<!doctype html><html><body>
<nav class="tabs" data-tabs><a href="/inbox/" data-section="inbox">Streaks</a></nav>
<div id="autoread" hidden data-linked="1" data-account="1" data-profile="p1"></div>
<p aria-live="polite" data-run-all-live></p>
<main id="main" data-section="home"><p id="who">{who}</p>{current}
<button type="button" id="sw" hx-post="/inbox/accounts/2/switch/"
        hx-vals='{{"inline": "1"}}' hx-swap="none">Use two</button></main>
</body></html>"""


TRIGGER = {
    "nyro:account": {"account": 2, "profile": "p2", "linked": False, "label": "Two"}
}


def switch(then, *, refetch="ok", seg=False):
    """Open account one, press the inline switch to account two, then return
    `then(page, loads)`. `refetch` is what the page fetch after the switch gets."""
    from playwright.sync_api import sync_playwright

    loads = []  # full document loads (not htmx or nav.js fetches)

    def site(route):
        request = route.request
        if request.method == "POST":
            route.fulfill(
                status=200, headers={"HX-Trigger": json.dumps(TRIGGER)}, body=""
            )
        elif request.headers.get("hx-request"):
            if refetch == "network":
                route.abort()
            elif refetch == "null":
                route.fulfill(status=500, body="down")
            else:
                route.fulfill(
                    content_type="text/html",
                    body=switch_page("Account two", 2, seg),
                )
        else:
            loads.append(1)
            route.fulfill(content_type="text/html", body=switch_page("Account one"))

    with sync_playwright() as pw:
        browser = chromium(pw)
        try:
            page = browser.new_page()
            page.route("http://site.test/**", site)
            page.goto("http://site.test/", wait_until="load")
            for name in ("htmx.min.js", "nav.js", "account-switch.js"):
                page.add_script_tag(path=str(JS / name))
            page.evaluate(
                """() => {
                  window.marker = 1;
                  window.changed = [];
                  window.addEventListener("nyro:account-changed",
                    (e) => window.changed.push(e.detail.account));
                }"""
            )
            return then(page, loads)
        finally:
            browser.close()


class AccountSwitchTests(SimpleTestCase):
    def test_inline_switch_updates_autoread_and_swaps_main(self):
        def go(page, loads):
            page.click("#sw")
            page.wait_for_function(
                "document.querySelector('#who').textContent === 'Account two'"
            )
            root = page.evaluate(
                """() => ({...document.getElementById("autoread").dataset})"""
            )
            return (
                root,
                page.evaluate("window.changed"),
                page.evaluate("window.marker"),
                loads,
            )

        root, changed, marker, loads = switch(go)
        self.assertEqual(root["account"], "2")
        self.assertEqual(root["profile"], "p2")
        self.assertEqual(root["linked"], "")  # an unlinked account: not "1"
        self.assertEqual(changed, [2])
        self.assertEqual(marker, 1)  # the page was not reloaded
        self.assertEqual(len(loads), 1)

    def test_focus_moves_to_the_account_in_use_and_it_is_announced_once(self):
        def go(page, loads):
            page.focus("#sw")
            page.keyboard.press("Enter")
            page.wait_for_function(
                "document.activeElement.getAttribute('aria-current') === 'true'"
            )
            return page.evaluate(
                """() => ({
                  tag: document.activeElement.tagName,
                  tabindex: document.activeElement.getAttribute("tabindex"),
                  inRow: !!document.activeElement.closest("[data-account-row]"),
                  said: document.querySelector("[data-run-all-live]").textContent,
                })"""
            )

        got = switch(go)
        self.assertEqual(got["tag"], "DIV")
        self.assertEqual(got["tabindex"], "-1")
        self.assertTrue(got["inRow"])
        self.assertEqual(got["said"], "Now using Two")

    def test_on_the_streaks_page_focus_goes_to_the_account_tab_in_use(self):
        def go(page, loads):
            page.click("#sw")
            page.wait_for_function(
                "document.activeElement.getAttribute('aria-current') === 'true'"
            )
            return page.evaluate(
                """() => ({
                  inSeg: !!document.activeElement.closest(".acct-seg"),
                  tabindex: document.activeElement.getAttribute("tabindex"),
                  text: document.activeElement.textContent,
                  said: document.querySelector("[data-run-all-live]").textContent,
                })"""
            )

        got = switch(go, seg=True)
        self.assertTrue(got["inSeg"])
        self.assertEqual(got["tabindex"], "-1")
        self.assertEqual(got["text"], "Account two")
        self.assertEqual(got["said"], "Now using Two")

    def test_a_tab_click_still_on_its_way_is_not_undone_by_a_switch(self):
        from playwright.sync_api import sync_playwright

        held = []
        state = {"switched": False}

        def inbox_page(who):
            return switch_page(who).replace(
                'data-section="home"', 'data-section="inbox"'
            )

        def site(route):
            request = route.request
            if request.method == "POST":
                state["switched"] = True
                route.fulfill(
                    status=200, headers={"HX-Trigger": json.dumps(TRIGGER)}, body=""
                )
            elif request.headers.get("hx-request"):
                if request.url.endswith("/inbox/") and not state["switched"]:
                    held.append(route)  # the tab's page: held back
                elif request.url.endswith("/inbox/"):
                    route.fulfill(
                        content_type="text/html", body=inbox_page("Inbox of two")
                    )
                else:
                    route.fulfill(
                        content_type="text/html", body=switch_page("Dashboard of two")
                    )
            else:
                route.fulfill(content_type="text/html", body=switch_page("Dashboard"))

        with sync_playwright() as pw:
            browser = chromium(pw)
            try:
                page = browser.new_page()
                page.route("http://site.test/**", site)
                page.goto("http://site.test/", wait_until="load")
                for name in ("htmx.min.js", "nav.js", "account-switch.js"):
                    page.add_script_tag(path=str(JS / name))
                page.click(".tabs a")  # the Streaks tab: its page is on the way
                page.wait_for_timeout(200)
                self.assertEqual(len(held), 1)
                page.click("#sw")  # a switch in the meantime
                page.wait_for_function(
                    "document.querySelector('#who').textContent === 'Inbox of two'"
                )
                # The tab's first, older answer arrives late: it must change nothing.
                with suppress(Exception):  # the request was already given up
                    held[0].fulfill(
                        content_type="text/html", body=inbox_page("Inbox of one")
                    )
                page.wait_for_timeout(300)
                got = page.evaluate(
                    "[document.querySelector('#who').textContent, location.pathname]"
                )
            finally:
                browser.close()
        self.assertEqual(got, ["Inbox of two", "/inbox/"])

    def test_a_failed_inline_switch_reloads(self):
        def reloads(page, loads):
            with page.expect_navigation():
                page.click("#sw")
            return page.evaluate("window.marker"), len(loads)

        def throws(page, loads):
            page.evaluate(
                "() => { window.htmx.swap = () => { throw new Error('x'); }; }"
            )
            return reloads(page, loads)

        # A network error, a page that is not OK, and a swap that throws.
        for refetch, then in (("network", reloads), ("null", reloads), ("ok", throws)):
            marker, loaded = switch(then, refetch=refetch)
            self.assertIsNone(marker, refetch)  # a new document
            self.assertEqual(loaded, 2, refetch)


# ---- read -------------------------------------------------------------------

READ_PAGE = """
<div id="autoread" hidden data-linked="1" data-account="1" data-profile="p1"
     data-url="http://127.0.0.1:18765" data-version="36"
     data-settings="/inbox/connection/" data-import="/inbox/import/"
     data-csrf="t" data-plan="/inbox/read-plan/"></div>
<div data-read-progress data-known="0" hidden>
  <span data-read-progress-text></span><b data-read-progress-count></b>
  <progress max="100" data-read-progress-bar></progress>
</div>
"""

# cfg.scan: the answer of GET /scan; cfg.scanStart: the status of POST /scan.
READ_FAKE = """
(cfg) => {
  window.calls = [];
  window.toasts = [];
  window.showToast = (text) => window.toasts.push(text);
  window.fetch = (url, opts) => {
    opts = opts || {};
    const method = opts.method || "GET";
    window.calls.push({ method, url, body: opts.body || null });
    let status = 200, data = {};
    if (url.startsWith("http://127.0.0.1")) {
      const path = url.replace("http://127.0.0.1:18765", "");
      if (path === "/status") data = cfg.status;
      else if (path === "/scan" && method === "POST") status = cfg.scanStart;
      else if (path === "/scan") data = cfg.scan;
    } else if (url.includes("/read-plan/")) {
      data = { plan: null };
    } else {
      data = { new: 0, renames: 0, changed: [] };
    }
    return Promise.resolve({
      status, ok: status < 400,
      text: () => Promise.resolve(JSON.stringify(data)),
      json: () => Promise.resolve(data),
    });
  };
  localStorage.setItem("laptopHelperToken", "tok");
  localStorage.setItem("autoReadChats", "off"); // no read of its own at load
}
"""

IDLE = {
    "version": 36,
    "can_scan": True,
    "running": False,
    "scanning": False,
    "busy": None,
}
READ_DONE = {
    "running": False,
    "phase": "done",
    "chats": [{"handle": "@a", "name": "A"}],
    "me": "me",
    "found": 1,
    "problem": "",
    "problem_kind": "",
}


def tick(page, times=1):
    for _ in range(times):
        page.wait_for_timeout(50)
        page.clock.run_for(2100)
        page.wait_for_timeout(50)


def started(pw, script, body, cfg, then):
    browser = chromium(pw)
    try:
        page = browser.new_page()
        page.clock.install()
        page.route(
            "http://site.test/**",
            lambda route: route.fulfill(
                content_type="text/html",
                body="<!doctype html><html><body>" + body + "</body></html>",
            ),
        )
        page.goto("http://site.test/", wait_until="load")
        page.evaluate(script, cfg)
        return then(page)
    finally:
        browser.close()


def read_cfg(**over):
    cfg = {"status": IDLE, "scan": READ_DONE, "scanStart": 202}
    cfg.update(over)
    return cfg


def posts(page, suffix, method="POST"):
    return [
        json.loads(c["body"] or "null")
        for c in page.evaluate("window.calls")
        if c["method"] == method and c["url"].endswith(suffix)
    ]


class ReadForTests(SimpleTestCase):
    def test_read_all_imports_each_account_with_its_own_id(self):
        from playwright.sync_api import sync_playwright

        def go(page):
            page.add_script_tag(path=str(JS / "autoread.js"))
            page.evaluate("window.results = []")
            seen = []
            for account, profile in ((2, "p2"), (3, "p3")):
                page.evaluate(
                    "(o) => window.nyroReadFor(o).then((r) => window.results.push(r))",
                    {"account": account, "profile": profile},
                )
                tick(page, 2)
                # Account 1 is on screen: another account's read paints nothing.
                seen.append(
                    page.evaluate(
                        "document.querySelector('[data-read-progress]').hidden"
                    )
                )
            return (
                page.evaluate("window.results"),
                posts(page, "/scan"),
                posts(page, "/import/"),
                seen,
            )

        with sync_playwright() as pw:
            results, scans, imports, hidden = started(
                pw, READ_FAKE, READ_PAGE, read_cfg(), go
            )
        self.assertEqual(results, [{"ok": True, "kind": ""}] * 2)
        self.assertEqual([s["profile"] for s in scans], ["p2", "p3"])
        self.assertEqual([i["account"] for i in imports], [2, 3])
        self.assertEqual(hidden, [True, True])

    def test_a_read_that_reaches_the_sign_in_page_resolves_signin(self):
        from playwright.sync_api import sync_playwright

        def go(page):
            page.add_script_tag(path=str(JS / "autoread.js"))
            page.evaluate(
                "window.nyroReadFor({account: 2, profile: 'p2'})"
                ".then((r) => { window.result = r; })"
            )
            tick(page, 2)
            return page.evaluate("window.result"), posts(page, "/stop")

        scan = {"running": True, "phase": "login", "found": 0}
        with sync_playwright() as pw:
            result, stops = started(pw, READ_FAKE, READ_PAGE, read_cfg(scan=scan), go)
        self.assertEqual(result, {"ok": False, "kind": "signin"})
        self.assertEqual(len(stops), 1)

    def test_a_failed_read_that_says_stopped_is_a_problem_unless_the_owner_stopped_it(
        self,
    ):
        from playwright.sync_api import sync_playwright

        def kind_of(problem, **extra):
            def go(page):
                page.add_script_tag(path=str(JS / "autoread.js"))
                page.evaluate(
                    "window.nyroReadFor({account: 2, profile: 'p2'})"
                    ".then((r) => { window.result = r; })"
                )
                tick(page, 2)
                return page.evaluate("window.result")

            scan = {"running": False, "phase": "error", "chats": [], "problem": problem}
            scan.update(extra)
            with sync_playwright() as pw:
                return started(pw, READ_FAKE, READ_PAGE, read_cfg(scan=scan), go)

        owner = "Stopped from the Settings page."
        tries = "Stopped after 3 tries in a row failed. Look at the TikTok window."
        self.assertEqual(
            kind_of(owner, problem_kind=""), {"ok": False, "kind": "stopped"}
        )
        self.assertEqual(kind_of(owner), {"ok": False, "kind": "stopped"})
        # TikTok's failure, not the owner: the list pauses, with or without a kind.
        self.assertEqual(
            kind_of(tries, problem_kind=""), {"ok": False, "kind": "check"}
        )
        self.assertEqual(kind_of(tries), {"ok": False, "kind": "check"})

    def test_a_read_going_for_another_account_is_taken_over_as_that_account(self):
        from playwright.sync_api import sync_playwright

        page_body = READ_PAGE + (
            '<script id="nyro-accounts" type="application/json">'
            '[{"account": 1, "profile": "p1", "label": "One"},'
            ' {"account": 2, "profile": "p2", "label": "Two"}]</script>'
        )
        running = {"running": True, "phase": "reading", "found": 3}

        def scan_calls(profile):
            status = dict(
                IDLE, scanning=True, busy={"kind": "read", "profile": profile}
            )

            def go(page):
                page.add_script_tag(path=str(JS / "autoread.js"))
                tick(page, 1)
                return (
                    page.evaluate(
                        "document.querySelector('[data-read-progress]').hidden"
                    ),
                    len(
                        [
                            c
                            for c in page.evaluate("window.calls")
                            if c["url"].endswith("/scan") and c["method"] == "GET"
                        ]
                    ),
                )

            with sync_playwright() as pw:
                return started(
                    pw,
                    READ_FAKE,
                    page_body,
                    read_cfg(status=status, scan=running),
                    go,
                )

        # Account 2 is read: this page (account 1) follows it, and draws no panel.
        hidden, polls = scan_calls("p2")
        self.assertTrue(hidden)
        self.assertGreaterEqual(polls, 2)
        # A profile that is no account of this page: it is not taken over at all.
        hidden, polls = scan_calls("p9")
        self.assertTrue(hidden)
        self.assertEqual(polls, 1)

    def test_a_409_at_read_start_resolves_busy(self):
        from playwright.sync_api import sync_playwright

        def go(page):
            page.add_script_tag(path=str(JS / "autoread.js"))
            page.evaluate(
                "window.nyroReadFor({account: 2, profile: 'p2'})"
                ".then((r) => { window.result = r; })"
            )
            page.wait_for_timeout(100)
            return page.evaluate("window.result")

        with sync_playwright() as pw:
            result = started(pw, READ_FAKE, READ_PAGE, read_cfg(scanStart=409), go)
        self.assertEqual(result, {"ok": False, "kind": "busy"})


# ---- send -------------------------------------------------------------------

SEND_PAGE = """
<button type="button" data-send-all data-helper="http://127.0.0.1:18765"
        data-sends="/inbox/sends/" data-csrf="t" data-account="1" data-profile="p1"
        data-emoji="1">Send now</button>
<button type="button" data-send-all-accounts>Send all</button>
<div data-send-progress hidden>
  <span data-send-progress-text></span><b data-send-progress-pct></b>
  <progress max="100" data-send-progress-bar></progress>
</div>
<script id="send-all-handles" type="application/json">["a", "b", "c", "d"]</script>
"""

# cfg.status: GET /status answers in order (the last repeats); cfg.runStatus: POST /run.
SEND_FAKE = """
(cfg) => {
  window.calls = [];
  window.toasts = [];
  window.showToast = (text) => window.toasts.push(text);
  window.statuses = cfg.statuses;
  window.fetch = (url, opts) => {
    opts = opts || {};
    const method = opts.method || "GET";
    window.calls.push({ method, url, body: opts.body || null,
                        headers: opts.headers || {} });
    let status = 200, data = {};
    if (url.startsWith("http://127.0.0.1")) {
      const path = url.replace("http://127.0.0.1:18765", "");
      if (path === "/run") status = cfg.runStatus;
      else if (path === "/stop") {
        if (cfg.afterStop) window.statuses = [cfg.afterStop];
      }
      else if (path === "/status") {
        const list = window.statuses;
        data = list.length > 1 ? list.shift() : list[0];
      }
    } else {
      data = { count: 1, failed_names: [], missing: [] };
    }
    return Promise.resolve({
      status, ok: status < 400,
      text: () => Promise.resolve(JSON.stringify(data)),
      json: () => Promise.resolve(data),
    });
  };
  localStorage.setItem("laptopHelperToken", "tok");
}
"""

OK_LAST = {
    "ok": True,
    "sent_handles": ["a"],
    "emoji_handles": [],
    "failed_handles": ["b"],
    "missing_handles": [],
    "problem": "",
    "problem_kind": "",
}
RUNNING = {
    "version": 36,
    "running": True,
    "busy": {"kind": "send", "profile": "p1"},
    "progress": {"done": 1, "total": 4},
}


def send_cfg(*statuses, run_status=202):
    versioned = [{"version": 36, **s} for s in statuses]
    return {"statuses": versioned, "runStatus": run_status}


def send_for(pw, cfg, account=2, profile="p2", ticks=3, handles=("a", "b")):
    """Start nyroSendFor and let `ticks` polls pass; return (page-less results)."""
    out = {}

    def go(page):
        page.add_script_tag(path=str(JS / "send-all.js"))
        page.evaluate(
            "(o) => window.nyroSendFor(o).then((r) => window.result = r)",
            {"account": account, "profile": profile, "handles": list(handles)},
        )
        tick(page, ticks)
        out["result"] = page.evaluate("window.result")
        out["runs"] = posts(page, "/run")
        out["sends"] = posts(page, "/inbox/sends/")
        out["toasts"] = page.evaluate("window.toasts")
        out["button"] = page.evaluate(
            """() => {
              const b = document.querySelector("[data-send-all]");
              return {text: b.textContent, disabled: b.disabled,
                      filling: b.classList.contains("is-filling"),
                      fill: b.style.getPropertyValue("--fill")};
            }"""
        )
        return out

    return started(pw, SEND_FAKE, SEND_PAGE, cfg, go)


class SendForTests(SimpleTestCase):
    def test_send_for_one_account_logs_with_its_own_account_id(self):
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            got = send_for(pw, send_cfg({"running": False, "last": OK_LAST}), account=2)
        self.assertEqual(
            got["result"], {"ok": True, "kind": "", "sent": 1, "failed": 1}
        )
        self.assertEqual(got["runs"][0]["profile"], "p2")
        self.assertEqual(got["runs"][0]["handles"], ["a", "b"])
        self.assertEqual(len(got["sends"]), 1)
        self.assertEqual(got["sends"][0]["account"], 2)
        self.assertEqual(got["sends"][0]["sent"], ["a"])
        # The button is back to normal once the log is posted.
        self.assertEqual(got["button"]["text"], "Send now")
        self.assertFalse(got["button"]["disabled"])

    def test_progress_shows_inside_send_now_for_its_own_account_only(self):
        from playwright.sync_api import sync_playwright

        def check(account, profile):
            cfg = send_cfg({**RUNNING, "busy": {"kind": "send", "profile": profile}})
            out = {}

            def go(page):
                page.add_script_tag(path=str(JS / "send-all.js"))
                page.evaluate(
                    "(o) => { window.nyroSendFor(o); }",
                    {"account": account, "profile": profile, "handles": ["a"] * 4},
                )
                tick(page, 1)
                out["button"] = page.evaluate(
                    """() => {
                      const b = document.querySelector("[data-send-all]");
                      return {text: b.textContent, disabled: b.disabled,
                              filling: b.classList.contains("is-filling"),
                              fill: b.style.getPropertyValue("--fill")};
                    }"""
                )
                out["panel"] = page.evaluate(
                    """() => {
                      const p = document.querySelector("[data-send-progress]");
                      return {hidden: p.hidden,
                              text: p.querySelector(
                                "[data-send-progress-text]").textContent};
                    }"""
                )
                out["other"] = page.evaluate(
                    "document.querySelector('[data-send-all-accounts]').textContent"
                )
                return out

            with sync_playwright() as pw:
                return started(pw, SEND_FAKE, SEND_PAGE, cfg, go)

        # The page shows account 1 (profile p1).
        own = check(1, "p1")
        self.assertEqual(own["button"]["text"], "Sending 1 of 4")
        self.assertTrue(own["button"]["filling"])
        self.assertEqual(own["button"]["fill"], "25%")
        self.assertTrue(own["button"]["disabled"])
        self.assertFalse(own["panel"]["hidden"])
        self.assertEqual(own["panel"]["text"], "Sent 1 of 4 chats")

        other = check(2, "p2")
        self.assertEqual(other["button"]["text"], "Nyro is busy")
        self.assertFalse(other["button"]["filling"])
        self.assertEqual(other["button"]["fill"], "")
        self.assertTrue(other["button"]["disabled"])
        self.assertTrue(other["panel"]["hidden"])
        # The list button is not Send now's to touch.
        self.assertEqual(other["other"], "Send all")

    def test_a_409_at_start_resolves_busy_and_starts_nothing(self):
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            got = send_for(pw, send_cfg({"running": False}, run_status=409), ticks=1)
        self.assertEqual(
            got["result"], {"ok": False, "kind": "busy", "sent": 0, "failed": 0}
        )
        self.assertEqual(got["sends"], [])
        self.assertEqual(got["toasts"], [])  # a list run waits and retries quietly
        self.assertFalse(got["button"]["disabled"])
        self.assertEqual(got["button"]["text"], "Send now")

    def test_a_signin_problem_kind_resolves_signin(self):
        from playwright.sync_api import sync_playwright

        last = {
            "ok": False,
            "problem": "TikTok wants you to sign in again.",
            "problem_kind": "signin",
        }
        with sync_playwright() as pw:
            got = send_for(pw, send_cfg({"running": False, "last": last}))
        self.assertEqual(got["result"]["kind"], "signin")
        self.assertFalse(got["result"]["ok"])
        self.assertEqual(got["sends"], [])

    def test_an_old_helper_problem_text_resolves_check(self):
        from playwright.sync_api import sync_playwright

        last = {"ok": False, "problem": "Something went wrong."}  # no problem_kind
        with sync_playwright() as pw:
            got = send_for(pw, send_cfg({"running": False, "last": last}))
        self.assertEqual(got["result"]["kind"], "check")
        self.assertFalse(got["result"]["ok"])

    def test_another_accounts_read_disables_send_now_until_the_helper_is_free(self):
        from playwright.sync_api import sync_playwright

        busy = {
            "running": False,
            "scanning": True,
            "busy": {"kind": "read", "profile": "p2"},
        }
        free = {"running": False, "scanning": False, "busy": None}

        def go(page):
            page.add_script_tag(path=str(JS / "send-all.js"))
            page.wait_for_timeout(100)
            state = """() => {
              const b = document.querySelector("[data-send-all]");
              return [b.textContent, b.disabled];
            }"""
            during = page.evaluate(state)
            page.clock.run_for(10100)
            page.wait_for_timeout(100)
            return during, page.evaluate(state)

        cfg = send_cfg(busy, free)
        with sync_playwright() as pw:
            during, after = started(pw, SEND_FAKE, SEND_PAGE, cfg, go)
        self.assertEqual(during, ["Nyro is busy", True])
        self.assertEqual(after, ["Send now", False])

    def test_only_the_owners_own_stop_is_stopped(self):
        from playwright.sync_api import sync_playwright

        owner = "Stopped from the Settings page."
        tries = "Stopped after 3 tries in a row failed. Look at the TikTok window."
        for problem, kind_key, want in (
            (owner, "", "stopped"),
            (owner, None, "stopped"),
            (tries, "", "error"),  # a failure on TikTok's side: the list pauses
            (tries, None, "check"),  # an older helper: any other text is "check"
        ):
            last = {"ok": False, "problem": problem}
            if kind_key is not None:
                last["problem_kind"] = kind_key
            with sync_playwright() as pw:
                got = send_for(pw, send_cfg({"running": False, "last": last}))
            self.assertEqual(got["result"]["kind"], want, (problem, kind_key))

    def test_a_run_stopped_by_the_page_for_taking_too_long_is_not_the_owners_stop(self):
        from playwright.sync_api import sync_playwright

        def go(page):
            page.add_script_tag(path=str(JS / "send-all.js"))
            page.evaluate(
                "(o) => { window.nyroSendFor(o).then((r) => { window.result = r; }); }",
                {"account": 2, "profile": "p2", "handles": ["a"]},
            )
            for _ in range(60):  # past the 80 seconds one chat is given
                tick(page, 1)
                if page.evaluate("window.result"):
                    break
            return page.evaluate("window.result"), posts(page, "/stop")

        # The first two answers are the look at load and the version check.
        cfg = send_cfg({"running": False}, {"running": False}, RUNNING)
        # Once the page has asked the helper to stop, the helper reports the stop.
        cfg["afterStop"] = {
            "version": 36,
            "running": False,
            "last": {
                "ok": False,
                "problem": "Stopped from the Settings page.",
                "problem_kind": "",
            },
        }
        with sync_playwright() as pw:
            result, stops = started(pw, SEND_FAKE, SEND_PAGE, cfg, go)
        self.assertEqual(len(stops), 1)
        self.assertEqual(result["kind"], "check")

    def test_a_page_without_a_send_now_button_can_still_send_for_an_account(self):
        from playwright.sync_api import sync_playwright

        # An account that is not linked, or the Streaks tab of one: the page frame
        # holds the addresses and the token; there is no [data-send-all] at all.
        bare = (
            '<div id="autoread" hidden data-account="4" data-profile="d" '
            'data-linked="" data-url="http://127.0.0.1:18765" '
            'data-sends="/inbox/sends/" data-csrf="tok-frame"></div>'
        )

        def go(page):
            page.add_script_tag(path=str(JS / "send-all.js"))
            page.evaluate(
                "(o) => window.nyroSendFor(o).then((r) => window.result = r)",
                {"account": 2, "profile": "p2", "handles": ["a", "b"]},
            )
            tick(page, 3)
            sends = [
                c
                for c in page.evaluate("window.calls")
                if c["url"].endswith("/inbox/sends/")
            ]
            return page.evaluate("window.result"), posts(page, "/run"), sends

        cfg = send_cfg({"running": False, "last": OK_LAST})
        with sync_playwright() as pw:
            result, runs, logs = started(pw, SEND_FAKE, bare, cfg, go)
        self.assertEqual(result["kind"], "")
        self.assertEqual(runs[0]["profile"], "p2")
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["headers"]["X-CSRFToken"], "tok-frame")
        self.assertEqual(json.loads(logs[0]["body"])["account"], 2)

    def test_the_rows_hear_when_a_send_begins_moves_on_and_ends(self):
        from playwright.sync_api import sync_playwright

        def go(page):
            page.add_script_tag(path=str(JS / "send-all.js"))
            page.evaluate(
                """() => {
                  window.events = [];
                  window.addEventListener("nyro:run-changed",
                    (e) => window.events.push(e.detail.kind + ":" + e.detail.state));
                  window.nyroSendFor({account: 2, profile: "p2", handles: ["a", "b"]});
                }"""
            )
            tick(page, 4)
            return page.evaluate("window.events")

        cfg = send_cfg(
            {"running": False},  # the look at load
            {"running": False},  # the version check before a second account's run
            RUNNING,
            {"running": False, "last": OK_LAST},
        )
        with sync_playwright() as pw:
            events = started(pw, SEND_FAKE, SEND_PAGE, cfg, go)
        self.assertEqual(events[0], "send:start")
        self.assertIn("send:progress", events)
        self.assertEqual(events[-1], "send:end")

    def test_with_an_older_helper_only_the_account_in_use_shows_as_sending(self):
        from playwright.sync_api import sync_playwright

        old = {"running": True, "progress": {"done": 1, "total": 4}}  # no busy key

        def button_words(active):
            body = (
                f'<div id="autoread" hidden data-account="{active}"></div>' + SEND_PAGE
            )

            def go(page):
                page.add_script_tag(path=str(JS / "send-all.js"))
                page.wait_for_timeout(150)
                return page.evaluate(
                    "document.querySelector('[data-send-all]').textContent"
                )

            with sync_playwright() as pw:
                return started(pw, SEND_FAKE, body, send_cfg(old), go)

        # The page's Send now button is account 1's.
        self.assertEqual(button_words(1), "Sending 1 of 4")
        self.assertEqual(button_words(2), "Nyro is busy")


# ---- send together ----------------------------------------------------------

# POST /run answers 202 with a run id; /status lists window.runs (set by the test).
TOGETHER_FAKE = """
(cfg) => {
  window.calls = [];
  window.toasts = [];
  window.results = [];
  window.runs = [];
  window.nextId = 7;
  window.showToast = (text) => window.toasts.push(text);
  window.fetch = (url, opts) => {
    opts = opts || {};
    const method = opts.method || "GET";
    window.calls.push({ method, url, body: opts.body || null });
    let status = 200, data = {};
    if (url.startsWith("http://127.0.0.1")) {
      const path = url.replace("http://127.0.0.1:18765", "");
      if (path === "/run") { status = 202; data = { ok: true, run: window.nextId++ }; }
      else if (path === "/status") {
        data = { version: 37, can_send_together: true, max_together: 2,
                 running: window.runs.some((r) => r.state === "running"),
                 runs: window.runs };
      }
    } else {
      data = { count: 1, failed_names: [], missing: [] };
    }
    return Promise.resolve({
      status, ok: status < 400,
      text: () => Promise.resolve(JSON.stringify(data)),
      json: () => Promise.resolve(data),
    });
  };
  localStorage.setItem("laptopHelperToken", "tok");
}
"""


def together_entry(run_id, profile, state="running", last=None, progress=None):
    return {
        "id": run_id,
        "profile": profile,
        "kind": "send",
        "together": True,
        "state": state,
        "progress": progress,
        "last": last,
    }


def start_together(page, account, profile, handles=("a", "b")):
    page.evaluate(
        "(o) => { window.nyroSendFor(o).then((r) => window.results.push(r)); }",
        {
            "account": account,
            "profile": profile,
            "handles": list(handles),
            "together": True,
        },
    )


def set_runs(page, runs):
    page.evaluate("(r) => { window.runs = r; }", runs)


def together_button(page):
    return page.evaluate(
        """() => {
          const b = document.querySelector("[data-send-all]");
          return {text: b.textContent, disabled: b.disabled,
                  fill: b.style.getPropertyValue("--fill")};
        }"""
    )


class TogetherSendForTests(SimpleTestCase):
    def test_together_send_logs_each_account_with_its_own_id(self):
        from playwright.sync_api import sync_playwright

        def go(page):
            page.add_script_tag(path=str(JS / "send-all.js"))
            start_together(page, 2, "p2")
            start_together(page, 3, "p3", ("x",))
            tick(page, 1)
            # Account 3 (run 8) ends first, with its own chats.
            set_runs(
                page,
                [
                    together_entry(7, "p2", progress={"done": 1, "total": 2}),
                    together_entry(
                        8,
                        "p3",
                        "done",
                        {**OK_LAST, "sent_handles": ["x"], "failed_handles": []},
                    ),
                ],
            )
            tick(page, 1)
            mid = posts(page, "/inbox/sends/")
            set_runs(
                page,
                [
                    together_entry(
                        7,
                        "p2",
                        "done",
                        {**OK_LAST, "sent_handles": ["a", "b"], "failed_handles": []},
                    ),
                    together_entry(8, "p3", "done", OK_LAST),
                ],
            )
            tick(page, 1)
            return {
                "runs": posts(page, "/run"),
                "mid": mid,
                "sends": posts(page, "/inbox/sends/"),
                "results": page.evaluate("window.results"),
            }

        with sync_playwright() as pw:
            got = started(pw, TOGETHER_FAKE, SEND_PAGE, {}, go)
        self.assertTrue(all(r["together"] is True for r in got["runs"]))
        self.assertEqual([r["profile"] for r in got["runs"]], ["p2", "p3"])
        self.assertEqual([(s["account"], s["sent"]) for s in got["mid"]], [(3, ["x"])])
        by_account = {s["account"]: s["sent"] for s in got["sends"]}
        self.assertEqual(by_account, {3: ["x"], 2: ["a", "b"]})
        self.assertEqual(len(got["sends"]), 2)  # each is recorded once
        self.assertEqual(sorted(r["sent"] for r in got["results"]), [1, 2])

    def test_a_done_entry_with_another_id_is_not_recorded(self):
        from playwright.sync_api import sync_playwright

        def go(page):
            page.add_script_tag(path=str(JS / "send-all.js"))
            start_together(page, 2, "p2")
            tick(page, 1)
            set_runs(
                page,
                [
                    together_entry(99, "p2", "done", OK_LAST),
                    together_entry(7, "p2", progress={"done": 1, "total": 2}),
                ],
            )
            tick(page, 1)
            return posts(page, "/inbox/sends/"), page.evaluate("window.results")

        with sync_playwright() as pw:
            sends, results = started(pw, TOGETHER_FAKE, SEND_PAGE, {}, go)
        self.assertEqual(sends, [])
        self.assertEqual(results, [])

    def test_a_reload_during_a_together_send_records_it_once(self):
        from playwright.sync_api import sync_playwright

        def go(page):
            page.add_script_tag(path=str(JS / "send-all.js"))
            start_together(page, 2, "p2")
            tick(page, 1)
            stored = page.evaluate("sessionStorage.getItem('sendRunsTogether')")
            page.reload(wait_until="load")
            page.evaluate(TOGETHER_FAKE, {})
            set_runs(page, [together_entry(7, "p2", "done", OK_LAST)])
            page.add_script_tag(path=str(JS / "send-all.js"))
            tick(page, 2)
            first = posts(page, "/inbox/sends/")
            left = page.evaluate("sessionStorage.getItem('sendRunsTogether')")
            page.reload(wait_until="load")
            page.evaluate(TOGETHER_FAKE, {})
            set_runs(page, [together_entry(7, "p2", "done", OK_LAST)])
            page.add_script_tag(path=str(JS / "send-all.js"))
            tick(page, 2)
            return stored, first, left, posts(page, "/inbox/sends/")

        with sync_playwright() as pw:
            stored, first, left, again = started(pw, TOGETHER_FAKE, SEND_PAGE, {}, go)
        saved_jobs = json.loads(stored)
        self.assertEqual(len(saved_jobs), 1)
        self.assertEqual(saved_jobs[0]["id"], 7)
        self.assertEqual(saved_jobs[0]["account"], 2)
        self.assertEqual([s["account"] for s in first], [2])
        self.assertIsNone(left)
        self.assertEqual(again, [])  # not recorded a second time

    def test_a_reload_before_the_run_answer_finds_the_run_by_its_profile(self):
        from playwright.sync_api import sync_playwright

        hang = """() => {
          const f = window.fetch;
          window.fetch = (u, o) =>
            u.endsWith("/run") ? new Promise(() => {}) : f(u, o);
        }"""

        def go(page):
            page.add_script_tag(path=str(JS / "send-all.js"))
            page.evaluate(hang)
            start_together(page, 2, "p2")
            tick(page, 1)
            stored = page.evaluate("sessionStorage.getItem('sendRunsTogether')")
            page.reload(wait_until="load")
            page.evaluate(TOGETHER_FAKE, {})
            set_runs(page, [together_entry(7, "p2", "done", OK_LAST)])
            page.add_script_tag(path=str(JS / "send-all.js"))
            tick(page, 2)
            return stored, posts(page, "/inbox/sends/")

        with sync_playwright() as pw:
            stored, sends = started(pw, TOGETHER_FAKE, SEND_PAGE, {}, go)
        saved_jobs = json.loads(stored)
        self.assertEqual([(j["account"], j["id"]) for j in saved_jobs], [(2, None)])
        self.assertEqual([s["account"] for s in sends], [2])

    def test_an_id_less_job_with_no_run_for_its_profile_is_dropped(self):
        from playwright.sync_api import sync_playwright

        hang = """() => {
          const f = window.fetch;
          window.fetch = (u, o) =>
            u.endsWith("/run") ? new Promise(() => {}) : f(u, o);
        }"""

        def go(page):
            page.add_script_tag(path=str(JS / "send-all.js"))
            page.evaluate(hang)
            start_together(page, 2, "p2")
            tick(page, 1)
            page.reload(wait_until="load")
            page.evaluate(TOGETHER_FAKE, {})
            set_runs(page, [together_entry(9, "p3", "done", OK_LAST)])
            page.add_script_tag(path=str(JS / "send-all.js"))
            tick(page, 2)
            return (
                posts(page, "/inbox/sends/"),
                page.evaluate("sessionStorage.getItem('sendRunsTogether')"),
            )

        with sync_playwright() as pw:
            sends, left = started(pw, TOGETHER_FAKE, SEND_PAGE, {}, go)
        self.assertEqual(sends, [])
        self.assertIsNone(left)

    def test_together_sends_show_no_toast_per_account(self):
        from playwright.sync_api import sync_playwright

        problem = {
            **OK_LAST,
            "ok": False,
            "problem": "Something went wrong.",
            "problem_kind": "check",
        }

        def go(page):
            page.add_script_tag(path=str(JS / "send-all.js"))
            start_together(page, 2, "p2")
            start_together(page, 3, "p3")
            tick(page, 1)
            set_runs(
                page,
                [
                    together_entry(7, "p2", "done", OK_LAST),
                    together_entry(8, "p3", "done", problem),
                ],
            )
            tick(page, 1)
            return page.evaluate("window.toasts"), page.evaluate("window.results")

        with sync_playwright() as pw:
            toasts, results = started(pw, TOGETHER_FAKE, SEND_PAGE, {}, go)
        self.assertEqual(toasts, [])
        self.assertEqual(sorted(r["kind"] for r in results), ["", "check"])

    def test_send_now_is_busy_while_a_together_job_runs(self):
        from playwright.sync_api import sync_playwright

        def check(account, profile):
            def go(page):
                page.add_script_tag(path=str(JS / "send-all.js"))
                start_together(page, account, profile, ("a",) * 4)
                tick(page, 1)
                set_runs(
                    page,
                    [together_entry(7, profile, progress={"done": 1, "total": 4})],
                )
                tick(page, 1)
                before = len(posts(page, "/run"))
                page.evaluate("document.querySelector('[data-send-all]').click()")
                tick(page, 1)
                return {
                    "button": together_button(page),
                    "extra_runs": len(posts(page, "/run")) - before,
                    "panel_hidden": page.evaluate(
                        "document.querySelector('[data-send-progress]').hidden"
                    ),
                }

            with sync_playwright() as pw:
                return started(pw, TOGETHER_FAKE, SEND_PAGE, {}, go)

        own = check(1, "p1")  # the page's Send now belongs to account 1
        self.assertEqual(own["button"]["text"], "Sending 1 of 4")
        self.assertEqual(own["button"]["fill"], "25%")
        self.assertTrue(own["button"]["disabled"])
        self.assertEqual(own["extra_runs"], 0)
        other = check(2, "p2")
        self.assertEqual(other["button"]["text"], "Nyro is busy")
        self.assertTrue(other["button"]["disabled"])
        self.assertEqual(other["extra_runs"], 0)
        self.assertTrue(other["panel_hidden"])

"""The no-reload account switch (assets/js/account-switch.js) and the per-account
read and send functions (nyroReadFor in autoread.js, nyroSendFor in send-all.js),
driven in a real Chromium against a fake helper and a fake site (fetch or the
network is replaced; nothing leaves the page). Time is a fake clock where polls
run."""

import json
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


def switch_page(who):
    return f"""<!doctype html><html><body>
<div id="autoread" hidden data-linked="1" data-account="1" data-profile="p1"></div>
<main id="main" data-section="home"><p id="who">{who}</p>
<button type="button" id="sw" hx-post="/inbox/accounts/2/switch/"
        hx-vals='{{"inline": "1"}}' hx-swap="none">Use two</button></main>
</body></html>"""


TRIGGER = {
    "nyro:account": {"account": 2, "profile": "p2", "linked": False, "label": "Two"}
}


def switch(then, *, refetch="ok"):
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
                route.fulfill(content_type="text/html", body=switch_page("Account two"))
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
    window.calls.push({ method, url, body: opts.body || null });
    let status = 200, data = {};
    if (url.startsWith("http://127.0.0.1")) {
      const path = url.replace("http://127.0.0.1:18765", "");
      if (path === "/run") status = cfg.runStatus;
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

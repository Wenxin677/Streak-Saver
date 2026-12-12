"""The read progress bar, "read now" and the import body of assets/js/autoread.js,
driven in a real Chromium against a fake helper (fetch is replaced; nothing leaves
the page). Time is a fake clock, so the 2 second polls cost nothing."""

import json
from pathlib import Path
from unittest import SkipTest

from django.test import SimpleTestCase

SCRIPT = Path(__file__).resolve().parents[2] / "assets/js/autoread.js"

PAGE = """
<div id="autoread" hidden data-linked="1" data-account="1" data-profile=""
     data-url="http://127.0.0.1:18765" data-version="21"
     data-settings="/inbox/connection/" data-import="/inbox/import/"
     data-csrf="t" data-plan="/inbox/read-plan/"></div>
<div data-read-progress data-known="{known}" hidden>
  <span data-read-progress-text></span><b data-read-progress-count></b>
  <progress max="100" data-read-progress-bar></progress>
</div>
"""

# `cfg.scans` are the answers of GET /scan in order (the last one repeats).
FAKE_FETCH = """
(cfg) => {
  window.calls = [];
  window.scans = cfg.scans;
  window.fetch = (url, opts) => {
    opts = opts || {};
    const method = opts.method || "GET";
    window.calls.push({ method, url, body: opts.body || null });
    let status = 200, data = {};
    if (url.startsWith("http://127.0.0.1")) {
      const path = url.replace("http://127.0.0.1:18765", "");
      if (path === "/status") data = cfg.status;
      else if (path === "/scan" && method === "POST") status = 202;
      else if (path === "/scan") {
        data = window.scans.length > 1 ? window.scans.shift() : window.scans[0];
      }
    } else if (url.includes("/read-plan/")) {
      status = cfg.planStatus || 200;
      data = cfg.plan === undefined ? { plan: null } : cfg.plan;
    } else {
      data = cfg.importReply;
    }
    return Promise.resolve({
      status, ok: status < 400,
      text: () => Promise.resolve(JSON.stringify(data)),
      json: () => Promise.resolve(data),
    });
  };
  localStorage.setItem("laptopHelperToken", "tok");
  for (const [k, v] of Object.entries(cfg.storage)) localStorage.setItem(k, v);
}
"""

IDLE = {"version": 21, "can_scan": True, "running": False, "scanning": False}


def launch(pw):
    try:
        return pw.chromium.launch()
    except Exception:  # noqa: BLE001
        return pw.chromium.launch(executable_path="/opt/pw-browsers/chromium")


def run(
    scans,
    *,
    known=0,
    status=None,
    storage=None,
    import_reply=None,
    plan=None,
    plan_status=200,
    then=None,
):
    """Load the page, start the script, let `ticks` polls pass, then return what
    `then(page)` reads. The first read starts by itself unless `storage` says the
    last one was a moment ago."""
    from playwright.sync_api import sync_playwright

    cfg = {
        "scans": scans,
        "status": status or IDLE,
        "storage": storage or {},
        "importReply": import_reply or {"new": 0, "renames": 0, "changed": []},
        "planStatus": plan_status,
    }
    if plan is not None:
        cfg["plan"] = plan
    html = "<!doctype html><html><body>" + PAGE.format(known=known) + "</body></html>"
    with sync_playwright() as pw:
        try:
            browser = launch(pw)
        except Exception as exc:  # noqa: BLE001
            raise SkipTest(f"no Chromium: {type(exc).__name__}") from exc
        try:
            page = browser.new_page()
            page.clock.install()
            page.route(
                "http://site.test/**",
                lambda route: route.fulfill(content_type="text/html", body=html),
            )
            page.goto("http://site.test/", wait_until="load")
            page.evaluate(FAKE_FETCH, cfg)
            page.add_script_tag(path=str(SCRIPT))
            return then(page)
        finally:
            browser.close()


def tick(page, times=1):
    """Let the 2 second poll fire `times` times, with the replies in between."""
    for _ in range(times):
        page.wait_for_timeout(50)
        page.clock.run_for(2100)
        page.wait_for_timeout(50)


def panel(page):
    return page.evaluate(
        """() => {
          const p = document.querySelector("[data-read-progress]");
          const bar = p.querySelector("progress");
          return {
            hidden: p.hidden,
            text: p.querySelector("[data-read-progress-text]").textContent,
            count: p.querySelector("[data-read-progress-count]").textContent,
            value: bar.hasAttribute("value") ? Number(bar.getAttribute("value")) : null,
          };
        }"""
    )


def calls(page):
    return page.evaluate("window.calls")


def reading(found, phase="reading"):
    return {
        "running": True,
        "phase": phase,
        "chats": None,
        "problem": "",
        "found": found,
    }


def done(chats=1, me=""):
    return {
        "running": False,
        "phase": "done",
        "chats": [{"handle": f"c{i}", "name": f"C{i}"} for i in range(chats)],
        "problem": "",
        "found": chats,
        "me": me,
    }


class ReadProgressTests(SimpleTestCase):
    def test_the_bar_shows_while_the_helper_reads(self):
        def check(page):
            tick(page)
            return panel(page)

        got = run([reading(10)], known=100, then=check)
        self.assertFalse(got["hidden"])
        self.assertEqual(got["text"], "Nyro is reading your chats…")
        self.assertEqual(got["count"], "10 found")
        self.assertEqual(got["value"], 10)

    def test_the_bar_says_when_tiktok_is_opening(self):
        got = run(
            [reading(0, "opening")], known=100, then=lambda p: (tick(p), panel(p))[1]
        )
        self.assertEqual(got["text"], "Nyro is opening TikTok…")
        self.assertIsNone(got["value"])

    def test_the_bar_fills_from_found_over_known_and_stops_at_95(self):
        got = run([reading(500)], known=100, then=lambda p: (tick(p), panel(p))[1])
        self.assertEqual(got["value"], 95)

    def test_the_bar_moves_without_a_value_when_nothing_is_known(self):
        got = run([reading(12)], known=0, then=lambda p: (tick(p), panel(p))[1])
        self.assertFalse(got["hidden"])
        self.assertIsNone(got["value"])
        self.assertEqual(got["count"], "12 found")

    def test_an_old_helper_without_found_gives_a_moving_bar_and_no_count(self):
        old = {"running": True, "phase": "reading", "chats": None}
        got = run([old], known=100, then=lambda p: (tick(p), panel(p))[1])
        self.assertIsNone(got["value"])
        self.assertEqual(got["count"], "")

    def test_the_bar_hides_after_the_chats_are_saved(self):
        def check(page):
            tick(page, 2)
            return panel(page), [c for c in calls(page) if c["url"] == "/inbox/import/"]

        got, imports = run([reading(1), done()], known=5, then=check)
        self.assertTrue(got["hidden"])
        self.assertEqual(len(imports), 1)

    def test_the_bar_hides_on_login_or_error(self):
        error = {
            "running": False,
            "phase": "error",
            "chats": None,
            "problem": "x",
            "found": 0,
            "me": "",
        }
        for last in (reading(0, "login"), error):
            with self.subTest(phase=last["phase"]):

                def check(page):
                    tick(page, 2)
                    return panel(page), calls(page)

                got, seen = run([reading(3), last], known=5, then=check)
                self.assertTrue(got["hidden"])
                self.assertFalse([c for c in seen if c["url"] == "/inbox/import/"])

    def test_the_bar_hides_when_the_helper_goes_away(self):
        def check(page):
            tick(page)
            page.evaluate(
                "() => { window.fetch = () => Promise.reject(new Error('down')); }"
            )
            tick(page, 3)  # three failed looks in a row before it gives up
            return panel(page)

        self.assertTrue(run([reading(3)], known=5, then=check)["hidden"])

    def test_the_bar_hides_when_the_read_takes_too_long(self):
        def check(page):
            tick(page)
            page.clock.run_for(5 * 60 * 1000)  # past the 4 minute limit
            tick(page, 2)
            return panel(page)

        self.assertTrue(run([reading(3)], known=5, then=check)["hidden"])

    def test_the_bar_comes_back_after_the_page_body_is_swapped(self):
        def check(page):
            tick(page)
            page.evaluate(
                """() => {
                  const p = document.querySelector("[data-read-progress]");
                  p.hidden = true; // a fresh page body arrives hidden
                  p.querySelector("[data-read-progress-text]").textContent = "";
                  document.body.dispatchEvent(
                    new Event("htmx:afterSettle", { bubbles: true }));
                }"""
            )
            return panel(page)

        got = run([reading(10)], known=100, then=check)
        self.assertFalse(got["hidden"])
        self.assertEqual(got["count"], "10 found")

    def test_read_now_starts_a_read_and_waits_until_it_ends(self):
        def check(page):
            page.evaluate(
                """() => {
                  const b = document.createElement("button");
                  b.setAttribute("data-read-now", "");
                  document.body.appendChild(b);
                }"""
            )
            page.click("[data-read-now]")
            page.wait_for_timeout(100)
            started = [
                c
                for c in calls(page)
                if c["url"].endswith("/scan") and c["method"] == "POST"
            ]
            busy = page.is_disabled("[data-read-now]")
            tick(page, 2)
            return len(started), busy, page.is_disabled("[data-read-now]")

        started, busy, after = run(
            [reading(1), done()],
            known=5,
            storage={"autoReadAt1": "9999999999999"},  # no read by the clock
            then=check,
        )
        self.assertEqual(started, 1)
        self.assertTrue(busy)
        self.assertFalse(after)

    def test_me_is_sent_with_the_import(self):
        def check(page):
            tick(page, 2)
            sent = [c for c in calls(page) if c["url"] == "/inbox/import/"]
            return json.loads(sent[0]["body"])

        body = run([reading(1), done(me="alice")], known=5, then=check)
        self.assertEqual(body["me"], "alice")
        self.assertEqual(body["account"], 1)
        self.assertEqual(len(body["chats"]), 1)

    def test_a_saved_read_records_its_save_time(self):
        def check(page):
            tick(page)
            page.wait_for_timeout(100)
            return page.evaluate("localStorage.getItem('nyroReadSave')")

        raw = run([done()], then=check)
        self.assertIsNotNone(raw)
        saved = json.loads(raw)
        self.assertGreaterEqual(saved["ms"], 0)
        self.assertGreater(saved["at"], 0)

    def test_a_missing_me_is_sent_as_an_empty_text(self):
        old = {
            "running": False,
            "phase": "done",
            "chats": [{"handle": "a", "name": "A"}],
            "problem": "",
        }

        def check(page):
            tick(page)
            sent = [c for c in calls(page) if c["url"] == "/inbox/import/"]
            return json.loads(sent[0]["body"])["me"]

        self.assertEqual(run([old], then=check), "")

    def test_renames_and_changed_chats_are_announced(self):
        reply = {
            "new": 0,
            "renames": 2,
            "changed": [{"from": f"Old{i}", "to": f"New{i}"} for i in range(5)],
        }

        def check(page):
            tick(page)
            page.wait_for_timeout(100)
            return page.locator(".toast-text").all_inner_texts()

        texts = run([done()], import_reply=reply, then=check)
        self.assertIn(
            "Nyro found 2 chat(s) that may have a new name. Check the dashboard.",
            texts,
        )
        shown = [t for t in texts if " is now " in t]
        self.assertEqual(
            shown, ["Old0 is now New0", "Old1 is now New1", "Old2 is now New2"]
        )

    def test_helper_text_is_never_html(self):
        evil = "<img src=x onerror=window.hacked=1>"
        reply = {
            "new": 0,
            "renames": 0,
            "changed": [{"from": evil, "to": evil}],
        }
        hostile = {
            "running": True,
            "phase": evil,
            "chats": None,
            "found": evil,
            "problem": evil,
        }

        during = run([hostile], known=100, then=lambda p: (tick(p), panel(p))[1])
        self.assertEqual(during["count"], "")  # a text is not a number
        self.assertIsNone(during["value"])

        def after(page):
            tick(page)
            page.wait_for_timeout(100)
            return (
                page.locator("img").count(),
                page.evaluate("window.hacked === undefined"),
                page.locator(".toast-text").all_inner_texts(),
                json.loads(
                    [c for c in calls(page) if c["url"] == "/inbox/import/"][0]["body"]
                )["me"],
            )

        bad_me = done(me=evil)
        images, safe, texts, me = run([bad_me], import_reply=reply, then=after)
        self.assertEqual(images, 0)
        self.assertTrue(safe)
        self.assertIn(f"{evil} is now {evil}", texts)
        self.assertEqual(
            me, evil[:30]
        )  # cut short, sent as text; the server validates it


class ReadNowTests(SimpleTestCase):
    RECENT = {"autoReadAt1": "9999999999999"}  # a read a moment ago, far ahead

    def test_read_now_ignores_the_30_minute_clock_and_the_off_switch(self):
        def check(page):
            page.wait_for_timeout(100)
            before = len([c for c in calls(page) if c["method"] == "POST"])
            started = page.evaluate("window.nyroReadNow()")
            posts = [c for c in calls(page) if c["method"] == "POST"]
            return before, started, [c["url"] for c in posts]

        storage = {**self.RECENT, "autoReadChats": "off"}
        before, started, posts = run([reading(1)], storage=storage, then=check)
        self.assertEqual(before, 0)  # nothing started by itself
        self.assertTrue(started)
        self.assertEqual(posts, ["http://127.0.0.1:18765/scan"])

    def test_read_now_shows_the_bar(self):
        def check(page):
            page.evaluate("window.nyroReadNow()")
            tick(page)
            return panel(page)

        got = run([reading(4)], known=8, storage=self.RECENT, then=check)
        self.assertFalse(got["hidden"])
        self.assertEqual(got["value"], 50)

    def test_read_now_refuses_while_a_scan_runs(self):
        busy = {**IDLE, "scanning": True}

        def check(page):
            started = page.evaluate("window.nyroReadNow()")
            return started, [c for c in calls(page) if c["method"] == "POST"]

        started, posts = run([reading(1)], status=busy, storage=self.RECENT, then=check)
        self.assertFalse(started)
        self.assertEqual(posts, [])

    def test_read_now_refuses_a_second_start_while_one_runs(self):
        def check(page):
            first = page.evaluate("window.nyroReadNow()")
            second = page.evaluate("window.nyroReadNow()")
            return first, second

        self.assertEqual(
            run([reading(1)], storage=self.RECENT, then=check), (True, False)
        )

    def test_read_now_declines_without_a_saved_token(self):
        def check(page):
            return page.evaluate("window.nyroReadNow()")

        from playwright.sync_api import sync_playwright

        html = "<!doctype html><html><body>" + PAGE.format(known=0) + "</body></html>"
        with sync_playwright() as pw:
            try:
                browser = launch(pw)
            except Exception as exc:  # noqa: BLE001
                raise SkipTest(f"no Chromium: {type(exc).__name__}") from exc
            try:
                page = browser.new_page()
                page.route(
                    "http://site.test/**",
                    lambda route: route.fulfill(content_type="text/html", body=html),
                )
                page.goto("http://site.test/", wait_until="load")
                page.add_script_tag(path=str(SCRIPT))
                self.assertIs(check(page), False)
            finally:
                browser.close()

    def test_read_now_says_so_without_a_saved_token(self):
        from playwright.sync_api import sync_playwright

        html = (
            "<!doctype html><html><body>"
            + PAGE.format(known=0)
            + "<button data-read-now>Read now</button></body></html>"
        )
        with sync_playwright() as pw:
            try:
                browser = launch(pw)
            except Exception as exc:  # noqa: BLE001
                raise SkipTest(f"no Chromium: {type(exc).__name__}") from exc
            try:
                page = browser.new_page()
                page.route(
                    "http://site.test/**",
                    lambda route: route.fulfill(content_type="text/html", body=html),
                )
                page.goto("http://site.test/", wait_until="load")
                page.add_script_tag(path=str(SCRIPT))
                page.click("[data-read-now]")
                toast = page.evaluate(
                    """() => {
                      const t = document.querySelector(".toast");
                      const a = t && t.querySelector("a");
                      if (!t) return null;
                      return { text: t.textContent, href: a && a.getAttribute("href") };
                    }"""
                )
            finally:
                browser.close()
        self.assertIsNotNone(toast)
        self.assertIn("not connected to Nyro", toast["text"])
        self.assertEqual(toast["href"], "/inbox/connection/")

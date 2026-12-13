"""The heartbeat of assets/js/warm.js, driven in a real Chromium against a fake
helper (fetch is replaced; nothing leaves the page). Time is a fake clock, and
the page's visibility and focus are set by the test."""

import json
from pathlib import Path
from unittest import SkipTest

from django.test import SimpleTestCase

SCRIPT = Path(__file__).resolve().parents[2] / "assets/js/warm.js"

PAGE = """
<div id="autoread" hidden data-linked="1" data-account="1" data-profile="acct1"
     data-url="http://127.0.0.1:18765"></div>
"""

# What templates/base.html writes with json_script: the linked accounts.
ACCOUNTS = [
    {"account": 1, "profile": "", "label": "Main"},
    {"account": 2, "profile": "acct1", "label": "Side </b>"},
    {"account": 3, "profile": "acct3", "label": "Third"},
]


def accounts_tag(accounts):
    return (
        '<script id="nyro-accounts" type="application/json">'
        + json.dumps(accounts).replace("<", "\\u003C")
        + "</script>"
    )


# `cfg.warm` is the status the helper answers on POST /warm.
SETUP = """
(cfg) => {
  window.calls = [];
  window.toasts = [];
  window.warmAnswer = cfg.answer;
  window.showToast = (text, bad) => window.toasts.push({ text, bad });
  window.fetch = (url, opts) => {
    opts = opts || {};
    const method = opts.method || "GET";
    const path = url.replace("http://127.0.0.1:18765", "");
    window.calls.push({ method, path, body: opts.body || null });
    let status = 200, data = {};
    if (path === "/status") data = cfg.status;
    else if (path === "/warm") {
      status = cfg.warm;
      data = { warm: window.warmAnswer };
    }
    return Promise.resolve({
      status, ok: status < 400,
      text: () => Promise.resolve(JSON.stringify(data)),
      json: () => Promise.resolve(data),
    });
  };
  if (cfg.battery === "hang") {
    navigator.getBattery = () => new Promise(() => {});
  } else if (cfg.battery) {
    const listeners = {};
    const manager = {
      charging: cfg.battery.charging,
      level: cfg.battery.level,
      addEventListener: (type, fn) => {
        (listeners[type] = listeners[type] || []).push(fn);
      },
    };
    window.nyroBattery = manager;
    window.nyroBatteryFire = (type) =>
      (listeners[type] || []).forEach((fn) => fn({ type }));
    navigator.getBattery = () => Promise.resolve(manager);
  } else {
    navigator.getBattery = undefined;
  }
  window.nyroState = { visible: true, focus: true };
  Object.defineProperty(document, "visibilityState", {
    get: () => (window.nyroState.visible ? "visible" : "hidden"),
  });
  document.hasFocus = () => window.nyroState.focus;
  localStorage.setItem("laptopHelperToken", "tok");
  for (const [k, v] of Object.entries(cfg.storage)) localStorage.setItem(k, v);
}
"""

CAN = {"version": 22, "can_warm": True}


def launch(pw):
    try:
        return pw.chromium.launch()
    except Exception:  # noqa: BLE001
        return pw.chromium.launch(executable_path="/opt/pw-browsers/chromium")


def run(
    *,
    status=None,
    storage=None,
    warm=200,
    battery=None,
    accounts=None,
    answer=None,
    then,
):
    from playwright.sync_api import sync_playwright

    cfg = {
        "status": CAN if status is None else status,
        "storage": storage or {},
        "warm": warm,
        "battery": battery,
        "answer": answer or [],
    }
    tag = accounts_tag(accounts) if accounts is not None else ""
    html = "<!doctype html><html><body>" + PAGE + tag + "</body></html>"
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
            page.evaluate(SETUP, cfg)
            page.add_script_tag(path=str(SCRIPT))
            page.wait_for_timeout(100)
            return then(page)
        finally:
            browser.close()


def advance(page, ms):
    page.wait_for_timeout(50)
    page.clock.run_for(ms)
    page.wait_for_timeout(50)


def paths(page):
    return [c["path"] for c in page.evaluate("window.calls")]


def beats(page):
    return paths(page).count("/warm")


class WarmBeatTests(SimpleTestCase):
    def test_beats_every_30_seconds_while_visible_and_focused(self):
        def check(page):
            first = beats(page)
            advance(page, 30_000)
            second = beats(page)
            advance(page, 30_000)
            body = [c for c in page.evaluate("window.calls") if c["path"] == "/warm"][0]
            return first, second, beats(page), json.loads(body["body"])

        first, second, third, body = run(then=check)
        self.assertEqual((first, second, third), (1, 2, 3))
        # No battery API and no saved mode: unreadable power, automatic mode.
        self.assertEqual(
            body,
            {
                "profile": "acct1",
                "power": None,
                "mode": "auto",
                "accounts": ["acct1"],
                "all_on_battery": False,
            },
        )

    def test_no_beat_while_hidden(self):
        def check(page):
            page.evaluate("window.nyroState.visible = false")
            before = beats(page)
            advance(page, 90_000)
            hidden = beats(page)
            page.evaluate(
                "window.nyroState.visible = true; window.nyroState.focus = false"
            )
            advance(page, 90_000)
            return before, hidden, beats(page)

        before, hidden, unfocused = run(then=check)
        self.assertEqual(hidden, before)
        self.assertEqual(unfocused, before)

    def test_a_beat_goes_at_once_on_return_to_the_tab(self):
        def check(page):
            page.evaluate("window.nyroState.visible = false")
            advance(page, 20_000)  # past the 10 second gap, before the next 30 s beat
            before = beats(page)
            page.evaluate(
                """() => {
                  window.nyroState.visible = true;
                  document.dispatchEvent(new Event("visibilitychange"));
                }"""
            )
            page.wait_for_timeout(50)
            return before, beats(page)

        before, after = run(then=check)
        self.assertEqual(after, before + 1)

    def test_no_beat_when_can_warm_is_missing(self):
        def check(page):
            advance(page, 90_000)
            page.evaluate("window.dispatchEvent(new Event('focus'))")
            page.wait_for_timeout(50)
            return paths(page)

        seen = run(status={"version": 22}, then=check)
        self.assertEqual(seen, ["/status"])

    def test_a_404_stops_the_beats(self):
        def check(page):
            advance(page, 90_000)
            return beats(page)

        self.assertEqual(run(warm=404, then=check), 1)

    def test_switch_off_stops_beats_and_closes(self):
        def check(page):
            page.evaluate(
                """() => {
                  localStorage.setItem("nyroWarm", "off");
                  window.dispatchEvent(
                    new CustomEvent("nyro:warm", { detail: { on: false } }));
                }"""
            )
            page.wait_for_timeout(50)
            before = beats(page)
            advance(page, 90_000)
            calls = page.evaluate("window.calls")
            closes = [c for c in calls if c["path"] == "/warm/close"]
            return before, beats(page), closes

        before, after, closes = run(then=check)
        self.assertEqual(after, before)
        self.assertEqual(len(closes), 1)
        # An empty body closes every window, not only the one in use.
        self.assertEqual(json.loads(closes[0]["body"]), {})

    def test_the_beat_carries_charging_and_level(self):
        def check(page):
            return [
                json.loads(c["body"])
                for c in page.evaluate("window.calls")
                if c["path"] == "/warm"
            ]

        bodies = run(battery={"charging": False, "level": 0.42}, then=check)
        self.assertEqual(len(bodies), 1)
        self.assertEqual(bodies[0]["power"], {"charging": False, "level": 0.42})

    def test_no_battery_api_sends_null_power(self):
        def check(page):
            return [
                json.loads(c["body"])
                for c in page.evaluate("window.calls")
                if c["path"] == "/warm"
            ]

        bodies = run(then=check)
        self.assertEqual(len(bodies), 1)
        self.assertIsNone(bodies[0]["power"])

    def test_a_hanging_battery_api_still_beats(self):
        def check(page):
            before = beats(page)
            advance(page, 2_100)
            calls = [c for c in page.evaluate("window.calls") if c["path"] == "/warm"]
            return before, [json.loads(c["body"]) for c in calls]

        before, bodies = run(battery="hang", then=check)
        self.assertEqual(before, 0)
        self.assertEqual(len(bodies), 1)
        self.assertIsNone(bodies[0]["power"])

    def test_the_beat_carries_the_saved_mode(self):
        def check(page):
            return [
                json.loads(c["body"])["mode"]
                for c in page.evaluate("window.calls")
                if c["path"] == "/warm"
            ]

        self.assertEqual(run(storage={"nyroPowerMode": "min"}, then=check), ["min"])
        self.assertEqual(run(storage={"nyroPowerMode": "full"}, then=check), ["full"])
        self.assertEqual(run(storage={"nyroPowerMode": "bogus"}, then=check), ["auto"])
        self.assertEqual(run(then=check), ["auto"])

    def test_a_charging_change_sends_a_beat_when_visible(self):
        def check(page):
            advance(page, 11_000)  # past the 10 second gap, before the 30 s beat
            before = beats(page)
            page.evaluate(
                "window.nyroBattery.charging = true;"
                " window.nyroBatteryFire('chargingchange')"
            )
            page.wait_for_timeout(50)
            visible = beats(page)
            page.evaluate("window.nyroState.visible = false")
            advance(page, 11_000)
            before_hidden = beats(page)
            page.evaluate("window.nyroBatteryFire('chargingchange')")
            page.wait_for_timeout(50)
            last = json.loads(
                [c for c in page.evaluate("window.calls") if c["path"] == "/warm"][
                    visible - 1
                ]["body"]
            )
            return before, visible, before_hidden, beats(page), last

        before, visible, before_hidden, hidden, last = run(
            battery={"charging": False, "level": 0.5}, then=check
        )
        self.assertEqual(visible, before + 1)
        self.assertEqual(hidden, before_hidden)
        self.assertEqual(last["power"], {"charging": True, "level": 0.5})


def warm_bodies(page):
    return [
        json.loads(c["body"])
        for c in page.evaluate("window.calls")
        if c["path"] == "/warm"
    ]


class WarmAccountsTests(SimpleTestCase):
    def test_the_beat_lists_accounts_active_first(self):
        bodies = run(accounts=ACCOUNTS, then=warm_bodies)
        self.assertEqual(bodies[0]["accounts"], ["acct1", "", "acct3"])

    def test_the_beat_caps_accounts_at_five_without_repeats(self):
        many = [{"account": i, "profile": f"p{i}", "label": f"A{i}"} for i in range(8)]
        bodies = run(accounts=many + many, then=warm_bodies)
        self.assertEqual(bodies[0]["accounts"], ["acct1", "p0", "p1", "p2", "p3"])

    def test_the_beat_works_without_the_accounts_element(self):
        bodies = run(then=warm_bodies)
        self.assertEqual(len(bodies), 1)
        self.assertEqual(bodies[0]["accounts"], ["acct1"])

    def test_the_beat_ignores_bad_accounts_json(self):
        for bad in ({"profile": "x"}, "text", [1, None, {"profile": 5}]):
            bodies = run(accounts=bad, then=warm_bodies)
            self.assertEqual(bodies[0]["accounts"], ["acct1"])

    def test_all_on_battery_defaults_to_false(self):
        self.assertIs(run(then=warm_bodies)[0]["all_on_battery"], False)
        bodies = run(storage={"nyroWarmAllOnBattery": "off"}, then=warm_bodies)
        self.assertIs(bodies[0]["all_on_battery"], False)

    def test_all_on_battery_is_sent_from_settings(self):
        bodies = run(storage={"nyroWarmAllOnBattery": "on"}, then=warm_bodies)
        self.assertIs(bodies[0]["all_on_battery"], True)

    def test_a_problem_toast_names_the_account_once(self):
        answer = [
            {"profile": "", "state": "ready", "problem": ""},
            {"profile": "acct3", "state": "closed", "problem": "signin"},
            {"profile": "acct1", "state": "closed", "problem": "check"},
        ]

        def check(page):
            advance(page, 30_000)
            advance(page, 30_000)
            return beats(page), page.evaluate("window.toasts")

        count, toasts = run(accounts=ACCOUNTS, answer=answer, then=check)
        self.assertGreaterEqual(count, 3)
        self.assertEqual(len(toasts), 2)
        texts = {t["text"] for t in toasts}
        self.assertIn(
            "Nyro could not keep Third ready: TikTok wants you to sign in again."
            " Use that account, then press Read chats on Settings.",
            texts,
        )
        self.assertIn(
            "Nyro could not keep Side </b> ready: TikTok did not show the chats."
            " Open that account and check TikTok.",
            texts,
        )

    def test_no_toast_without_a_problem_or_without_showtoast(self):
        def quiet(page):
            return page.evaluate("window.toasts")

        answer = [{"profile": "", "state": "ready", "problem": ""}]
        self.assertEqual(run(accounts=ACCOUNTS, answer=answer, then=quiet), [])

        def check(page):
            page.evaluate("delete window.showToast")
            advance(page, 30_000)
            return beats(page)

        bad = [{"profile": "", "state": "closed", "problem": "signin"}]
        self.assertEqual(run(answer=bad, then=check), 2)


def with_reads(page, answer):
    """Count the quiet reads the page asks for; the next /warm answer is `answer`."""
    page.evaluate(
        """(answer) => {
          window.reads = [];
          window.nyroReadNow = (opts) => {
            window.reads.push(opts);
            return Promise.resolve(true);
          };
          window.warmAnswer = answer;
        }""",
        answer,
    )


def reads(page):
    return page.evaluate("window.reads")


def entry(profile, seq):
    return {"profile": profile, "state": "ready", "problem": "", "seq": seq}


class WarmSeqTests(SimpleTestCase):
    def test_a_seq_rise_starts_a_quiet_read_now(self):
        def check(page):
            with_reads(page, [entry("acct1", 4)])
            advance(page, 30_000)  # still 4: nothing
            same = reads(page)
            page.evaluate(
                "window.warmAnswer = [{profile: 'acct1', state: 'ready', seq: 5}]"
            )
            advance(page, 30_000)
            rose = reads(page)
            advance(page, 30_000)  # still 5: nothing more
            return same, rose, reads(page)

        same, rose, later = run(answer=[entry("acct1", 4)], then=check)
        self.assertEqual(same, [])
        self.assertEqual(rose, [{"quiet": True}])
        self.assertEqual(later, [{"quiet": True}])

    def test_the_first_seq_only_sets_the_baseline(self):
        def check(page):
            with_reads(page, [entry("acct1", 7)])
            advance(page, 30_000)
            return reads(page)

        # The first answer already says 3; a later 7 is a rise, 3 itself is not.
        self.assertEqual(run(answer=[entry("acct1", 3)], then=check), [{"quiet": True}])

        def baseline(page):
            with_reads(page, [entry("acct1", 9)])
            page.evaluate(
                "window.warmAnswer = [{profile: 'acct1', state: 'ready', seq: 9}]"
            )
            advance(page, 30_000)
            return reads(page)

        self.assertEqual(run(answer=[entry("acct1", 9)], then=baseline), [])

    def test_a_seq_rise_of_another_account_does_nothing(self):
        def check(page):
            with_reads(page, [entry("acct1", 1), entry("acct3", 8)])
            advance(page, 30_000)
            return reads(page)

        self.assertEqual(
            run(answer=[entry("acct1", 1), entry("acct3", 2)], then=check), []
        )

    def test_bad_seq_values_and_a_missing_reader_are_ignored(self):
        def check(page):
            with_reads(page, [])
            for bad in ("5", 2.5, None, -1, True):
                page.evaluate(
                    "(v) => { window.warmAnswer ="
                    " [{profile: 'acct1', state: 'ready', seq: v}]; }",
                    bad,
                )
                advance(page, 30_000)
            seen = reads(page)
            page.evaluate("delete window.nyroReadNow")
            page.evaluate(
                "window.warmAnswer = [{profile: 'acct1', state: 'ready', seq: 50}]"
            )
            advance(page, 30_000)
            return seen, beats(page)

        seen, count = run(answer=[entry("acct1", 1)], then=check)
        self.assertEqual(seen, [])
        self.assertGreaterEqual(count, 7)

    def test_a_failing_quiet_read_stays_silent(self):
        def check(page):
            page.evaluate(
                "window.nyroReadNow = () => Promise.reject(new Error('no'));"
                " window.warmAnswer = [{profile: 'acct1', state: 'ready', seq: 2}]"
            )
            advance(page, 30_000)
            first = beats(page)
            advance(page, 30_000)
            return first, beats(page), page.evaluate("window.toasts")

        first, second, toasts = run(answer=[entry("acct1", 1)], then=check)
        self.assertEqual(second, first + 1)
        self.assertEqual(toasts, [])

    def test_a_seq_drop_after_a_window_reopens_resets_the_baseline(self):
        def check(page):
            with_reads(page, [entry("acct1", 0)])
            advance(page, 30_000)  # 5 -> 0: the window reopened, no read
            dropped = len(reads(page))
            seen = []
            for seq in (1, 2):
                page.evaluate(
                    "(v) => { window.warmAnswer ="
                    " [{profile: 'acct1', state: 'ready', seq: v}]; }",
                    seq,
                )
                advance(page, 30_000)
                seen.append(len(reads(page)))
            return dropped, seen

        dropped, seen = run(answer=[entry("acct1", 5)], then=check)
        self.assertEqual(dropped, 0)
        self.assertEqual(seen, [1, 2])

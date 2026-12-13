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

# `cfg.warm` is the status the helper answers on POST /warm.
SETUP = """
(cfg) => {
  window.calls = [];
  window.fetch = (url, opts) => {
    opts = opts || {};
    const method = opts.method || "GET";
    const path = url.replace("http://127.0.0.1:18765", "");
    window.calls.push({ method, path, body: opts.body || null });
    let status = 200, data = {};
    if (path === "/status") data = cfg.status;
    else if (path === "/warm") { status = cfg.warm; data = { warm: [] }; }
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


def run(*, status=None, storage=None, warm=200, battery=None, then):
    from playwright.sync_api import sync_playwright

    cfg = {
        "status": CAN if status is None else status,
        "storage": storage or {},
        "warm": warm,
        "battery": battery,
    }
    html = "<!doctype html><html><body>" + PAGE + "</body></html>"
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
        self.assertEqual(body, {"profile": "acct1", "power": None, "mode": "auto"})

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
        self.assertEqual(json.loads(closes[0]["body"]), {"profile": "acct1"})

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

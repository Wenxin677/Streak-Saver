"""The chat-list reader: the pure parts, and the page script in a real Chromium."""

import time
import unittest
from unittest import mock

from laptop import scan

PAGE = """
<div data-e2e="chat-list" style="height:100px;overflow:auto">
 <div data-e2e="chat-list-item"><a href="/@mia">x</a>
   <span data-e2e="dm-avatar">
     <img src="https://p16.tiktokcdn.com/mia.jpeg" alt=""></span>
   <span data-e2e="chat-nickname">Mia</span><p data-e2e="chat-lastmsg">see you</p>
   <span>\U0001f525 41</span></div>
 <div data-e2e="chat-list-item"><span data-e2e="chat-nickname">Sam</span>
   <span data-e2e="chat-uniqueid">@sam</span></div>
 <div data-e2e="chat-list-item"><a href="/@mia">x</a>
   <span data-e2e="chat-nickname">Mia again</span></div>
</div>
"""


class FakeContext:
    def __init__(self, signed_in):
        self.signed_in = signed_in
        self.closed = False
        self.pages = []

    def new_page(self):
        from unittest import mock

        return mock.MagicMock()

    def cookies(self):
        return [{"name": "sessionid"}] if self.signed_in else []

    def close(self):
        self.closed = True


class WaitForChatsTests(unittest.TestCase):
    def test_wait_for_chats_time_out_raises_chats_not_shown(self):
        page = mock.MagicMock()
        page.locator.return_value.count.return_value = 0
        sel = mock.Mock(CHAT_ROW="row")
        with self.assertRaises(scan.ChatsNotShown) as caught:
            scan.wait_for_chats(page, mock.Mock(), sel, lambda: False, print, wait=0)
        self.assertEqual(
            str(caught.exception),
            "TikTok did not show your chats. Press Connect to try again.",
        )
        self.assertIsInstance(caught.exception, scan.ScanError)


class ReopenToSignInTests(unittest.TestCase):
    """A signed-out off-screen window is closed and a visible one opened."""

    def run_scan(self, signed_in, reopen=True):
        import types
        from unittest import mock

        launches, heard = [], []

        def launcher(pw, profile, background=False):
            ctx = FakeContext(signed_in)
            launches.append((background, ctx))
            return ctx

        sel = types.SimpleNamespace(
            SESSION_COOKIE="sessionid", CHAT_ROW="x", MESSAGES_URL="https://t"
        )

        def fake_wait(page, context, sel_, should_stop, say, wait=0):
            say("login")  # the sign-in wait begins

        pw_mod = mock.MagicMock()
        with (
            mock.patch.dict(
                "sys.modules",
                {"playwright": pw_mod, "playwright.sync_api": pw_mod},
            ),
            mock.patch.object(scan, "wait_for_chats", fake_wait),
            mock.patch.object(
                scan,
                "read_chats",
                lambda page, s, ids=None, found=None, **_: [{"name": "A"}],
            ),
        ):
            pw_mod.Error = type("Error", (Exception,), {})
            chats = scan.scan(
                "p",
                lambda: False,
                heard.append,
                background=True,
                reopen_to_sign_in=reopen,
                selectors=sel,
                launcher=launcher,
            )
        return chats, launches, heard

    def test_signed_out_closes_the_hidden_window_and_opens_a_visible_one(self):
        chats, launches, heard = self.run_scan(signed_in=False)
        self.assertEqual([b for b, _ in launches], [True, False])
        self.assertTrue(launches[0][1].closed)
        self.assertEqual(heard, ["login", "login", "reading"][: len(heard)])
        self.assertTrue(chats)

    def test_signed_in_stays_in_the_background(self):
        chats, launches, _ = self.run_scan(signed_in=True)
        self.assertEqual([b for b, _ in launches], [True])
        self.assertTrue(chats)

    def test_without_the_flag_no_visible_window_is_opened(self):
        _, launches, _ = self.run_scan(signed_in=False, reopen=False)
        self.assertEqual([b for b, _ in launches], [True])


class ScanOnceTimesTests(unittest.TestCase):
    def test_scan_once_adds_launch_load_and_total_times(self):
        import types

        sel = types.SimpleNamespace(
            SESSION_COOKIE="sessionid", CHAT_ROW="x", MESSAGES_URL="https://t"
        )

        def fake_read(page, s, ids=None, found=None, **_):
            scan.LAST_STATS.clear()
            return [{"name": "A"}]

        pw_mod = mock.MagicMock()
        pw_mod.Error = type("Error", (Exception,), {})
        with (
            mock.patch.dict(
                "sys.modules", {"playwright": pw_mod, "playwright.sync_api": pw_mod}
            ),
            mock.patch.object(scan, "wait_for_chats", lambda *a, **k: None),
            mock.patch.object(scan, "read_chats", fake_read),
        ):
            scan.scan(
                "p",
                lambda: False,
                lambda phase: None,
                selectors=sel,
                launcher=lambda pw, profile, background=False: FakeContext(True),
            )
        times = scan.LAST_STATS["times"]
        for key in ("launch_ms", "load_ms", "names_ms", "total_ms"):
            self.assertIsInstance(times[key], int)
            self.assertGreaterEqual(times[key], 0)
        self.assertGreaterEqual(times["total_ms"], times["launch_ms"])


class PureTests(unittest.TestCase):
    def test_key_is_the_link_then_the_at_name_then_the_name(self):
        self.assertEqual(scan.chat_key("mia", "@m", "Mia"), "@mia")
        self.assertEqual(scan.chat_key("", "@m", "Mia"), "@m")
        self.assertEqual(scan.chat_key("", "", "Mia"), "Mia")

    def test_rows_become_chats_without_repeats_or_empties(self):
        rows = [
            {"name": "Mia", "link": "mia", "handle": "", "preview": "hi"},
            {"name": "Mia 2", "link": "mia", "handle": "", "preview": ""},
            {"name": "", "link": "", "handle": "", "preview": ""},
            {"name": "x" * 500, "link": "", "handle": "", "preview": "p" * 500},
        ]
        chats = scan.chats_from_rows(rows)
        self.assertEqual([c["handle"] for c in chats], ["@mia", "x" * 200])
        self.assertEqual(len(chats[1]["preview"]), 300)

    def test_chats_with_the_same_name_and_no_link_are_kept_apart(self):
        rows = [
            {"name": "Team", "key": "Team"},
            {"name": "Team", "key": "Team#2"},
        ]
        self.assertEqual(
            [c["handle"] for c in scan.chats_from_rows(rows)], ["Team", "Team#2"]
        )

    def test_only_https_picture_links_are_kept(self):
        rows = [
            {"name": "A", "link": "a", "avatar": "https://p16.tiktokcdn.com/a.jpeg"},
            {"name": "B", "link": "b", "avatar": "http://p16.tiktokcdn.com/b.jpeg"},
            {"name": "C", "link": "c", "avatar": "javascript:alert(1)"},
            {"name": "D", "link": "d", "avatar": "https://x.com/" + "a" * 1000},
            {"name": "E", "link": "e", "avatar": 5},
            {"name": "F", "link": "f"},
        ]
        avatars = [c["avatar"] for c in scan.chats_from_rows(rows)]
        self.assertEqual(avatars, ["https://p16.tiktokcdn.com/a.jpeg"] + [""] * 5)

    def test_the_page_names_load(self):
        sel = scan.load_selectors()
        self.assertTrue(sel.CHAT_ROW)
        self.assertIn("=>", sel.READ_ROWS)


class PageTests(unittest.TestCase):
    def test_reads_a_page_shaped_like_the_inbox_and_ignores_the_flame(self):
        from playwright.sync_api import sync_playwright

        sel = scan.load_selectors()
        try:
            with sync_playwright() as pw:
                try:
                    browser = pw.chromium.launch()
                except Exception:  # noqa: BLE001
                    browser = pw.chromium.launch(
                        executable_path="/opt/pw-browsers/chromium"
                    )
                page = browser.new_page()
                page.set_content(PAGE)
                chats = scan.read_chats(page, sel)
                browser.close()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"no Chromium: {type(exc).__name__}") from exc
        self.assertEqual([c["handle"] for c in chats], ["@mia", "@sam"])
        self.assertEqual(chats[0]["name"], "Mia")
        self.assertNotIn("41", chats[0]["name"] + chats[0]["preview"])
        self.assertEqual(chats[0]["avatar"], "https://p16.tiktokcdn.com/mia.jpeg")
        self.assertEqual(chats[1]["avatar"], "")


LAZY_PAGE = """
<div data-e2e="chat-list" id="box" style="height:300px;overflow:auto"></div>
<script>
  const box = document.getElementById("box");
  let n = 0, loading = false;
  function more() {
    if (loading || n >= 230) return;
    loading = true;
    setTimeout(() => {
      for (let i = 0; i < 40 && n < 230; i++, n++) {
        const d = document.createElement("div");
        d.setAttribute("data-e2e", "chat-list-item");
        d.style.height = "60px";
        d.innerHTML = '<a href="/@user' + n + '">x</a>' +
          '<span data-e2e="chat-nickname">User ' + n + '</span>';
        box.appendChild(d);
      }
      loading = false;
    }, 200);
  }
  box.addEventListener("scroll", () => {
    if (box.scrollTop + box.clientHeight >= box.scrollHeight - 5) more();
  });
  more();
</script>
"""


class LazyListTests(unittest.TestCase):
    def test_reads_a_list_that_loads_more_chats_as_it_is_scrolled(self):
        from playwright.sync_api import sync_playwright

        sel = scan.load_selectors()
        try:
            with sync_playwright() as pw:
                try:
                    browser = pw.chromium.launch()
                except Exception:  # noqa: BLE001
                    browser = pw.chromium.launch(
                        executable_path="/opt/pw-browsers/chromium"
                    )
                page = browser.new_page()
                page.set_content(LAZY_PAGE)
                page.wait_for_timeout(500)
                chats = scan.read_chats(page, sel)
                browser.close()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"no Chromium: {type(exc).__name__}") from exc
        self.assertEqual(len(chats), 230)
        self.assertEqual(chats[0]["handle"], "@user0")
        self.assertEqual(chats[-1]["handle"], "@user229")


SAME_NAME_PAGE = """
<div data-e2e="chat-list" style="height:100px;overflow:auto">
 <div data-e2e="chat-list-item"><span data-e2e="chat-nickname">Team</span></div>
 <div data-e2e="chat-list-item"><span data-e2e="chat-nickname">Team</span></div>
 <div data-e2e="chat-list-item"><a href="/@mia">x</a>
   <span data-e2e="chat-nickname">Mia</span></div>
 <div data-e2e="chat-list-item"><span data-e2e="chat-nickname">Team</span></div>
</div>
"""


class SameNameTests(unittest.TestCase):
    def test_same_named_chats_without_links_are_not_merged(self):
        from playwright.sync_api import sync_playwright

        sel = scan.load_selectors()
        try:
            with sync_playwright() as pw:
                try:
                    browser = pw.chromium.launch()
                except Exception:  # noqa: BLE001
                    browser = pw.chromium.launch(
                        executable_path="/opt/pw-browsers/chromium"
                    )
                page = browser.new_page()
                page.set_content(SAME_NAME_PAGE)
                chats = scan.read_chats(page, sel)
                browser.close()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"no Chromium: {type(exc).__name__}") from exc
        self.assertEqual(
            [c["handle"] for c in chats], ["Team", "Team#2", "@mia", "Team#3"]
        )
        self.assertEqual(scan.LAST_STATS["rows"], 4)
        self.assertEqual(scan.LAST_STATS["same_name"], 2)
        self.assertEqual(scan.LAST_STATS["stop"], "end")


class NameTests(unittest.TestCase):
    def name(self, **row):
        return scan.display_name(row)

    def test_an_activity_line_or_the_last_message_is_not_a_name(self):
        self.assertEqual(self.name(name="You sent a sticker", link="mia"), "@mia")
        self.assertEqual(self.name(name="sent a sticker", handle="@sam"), "@sam")
        self.assertEqual(
            self.name(name="You shared a video", link="", handle=""), "Unknown chat"
        )
        self.assertEqual(
            self.name(name="see you", preview="see you", link="mia"), "@mia"
        )

    def test_blank_and_invisible_names_fall_back(self):
        self.assertEqual(self.name(name="​ ‍", link="kim"), "@kim")

    def test_real_names_are_kept(self):
        self.assertEqual(self.name(name="Lyvan\U0001f4ab"), "Lyvan\U0001f4ab")
        self.assertEqual(self.name(name="5ive", link="x"), "5ive")
        self.assertEqual(self.name(name="Youssef", link="x"), "Youssef")


class UnnamedChatTests(unittest.TestCase):
    PLACEHOLDER = (
        "This message type isn\u2019t supported. "
        "Download TikTok app to view this message."
    )

    def row(self, **kw):
        return {
            "name": self.PLACEHOLDER,
            "preview": self.PLACEHOLDER,
            "avatar": "",
            **kw,
        }

    def test_placeholder_text_is_not_a_name_and_the_chat_is_kept(self):
        chats = scan.chats_from_rows([self.row()])
        self.assertEqual([c["name"] for c in chats], ["Unnamed chat"])
        self.assertEqual([c["handle"] for c in chats], ["Unnamed chat"])

    def test_several_unnamed_chats_are_kept_apart(self):
        rows = [(k, r) for k, r, _ in scan._snapshot_indexed([self.row(), self.row()])]
        self.assertEqual([k for k, _ in rows], ["Unnamed chat", "Unnamed chat#2"])

    def test_a_link_still_names_the_chat(self):
        self.assertEqual(scan.display_name(self.row(link="mia")), "@mia")

    def test_a_blank_name_with_a_picture_is_kept(self):
        row = {"name": "", "avatar": "https://p16.tiktokcdn.com/a.jpg"}
        self.assertEqual(scan.display_name(row), "Unnamed chat")
        self.assertFalse(scan.not_a_chat(row))


class SymbolNameTests(unittest.TestCase):
    def row(self, name):
        return {
            "name": name,
            "labeled": True,
            "preview": "\U0001f525",
            "avatar": "https://p16.tiktokcdn.com/a.jpg",
        }

    def test_chats_named_by_symbols_are_kept(self):
        chats = scan.chats_from_rows([self.row("^.^"), self.row("\U0001f436")])
        self.assertEqual([c["name"] for c in chats], ["^.^", "\U0001f436"])
        self.assertEqual([c["handle"] for c in chats], ["~^.^", "~\U0001f436"])

    def test_the_server_keeps_those_keys(self):
        from inbox.services import not_a_chat

        self.assertFalse(not_a_chat("~^.^"))
        self.assertFalse(not_a_chat("~\U0001f436#2"))
        self.assertTrue(not_a_chat("\U0001f525"))

    def test_same_symbol_name_twice_is_kept_apart(self):
        keys = [k for k, _ in scan._snapshot([self.row("^.^"), self.row("^.^")])]
        self.assertEqual(keys, ["~^.^", "~^.^#2"])

    def test_a_symbol_name_not_from_the_label_is_still_not_a_chat(self):
        row = {**self.row("\U0001f525"), "labeled": False}
        self.assertTrue(scan.not_a_chat(row))


class ActivityNamePageTests(unittest.TestCase):
    def test_a_last_message_in_the_name_place_is_not_read_as_the_name(self):
        from playwright.sync_api import sync_playwright

        sel = scan.load_selectors()
        html = (
            '<div data-e2e="chat-list">'
            '<div data-e2e="chat-list-item"><a href="/@mia"></a>'
            '<span data-e2e="chat-nickname">You sent a sticker</span>'
            '<span>Mia</span><p data-e2e="chat-lastmsg">You sent a sticker</p></div>'
            "</div>"
        )
        try:
            with sync_playwright() as pw:
                try:
                    browser = pw.chromium.launch()
                except Exception:  # noqa: BLE001
                    browser = pw.chromium.launch(
                        executable_path="/opt/pw-browsers/chromium"
                    )
                page = browser.new_page()
                page.set_content(html)
                rows = scan._read_rows(page, sel)
                browser.close()
        except Exception as exc:  # noqa: BLE001
            self.skipTest(f"no browser: {exc}")
        self.assertEqual(rows[0]["name"], "Mia")


class SymbolNamePageTests(unittest.TestCase):
    def test_rows_named_by_symbols_and_a_nameless_row_are_all_read(self):
        from playwright.sync_api import sync_playwright

        sel = scan.load_selectors()
        img = '<img src="https://p16.tiktokcdn.com/a.jpg">'
        nick = '<span data-e2e="dm-new-conversation-nickname">'
        last = '<p data-e2e="chat-lastmsg">'
        row = '<div data-e2e="dm-new-conversation-item">'
        when = "<i>\u00b7 11/5/2026</i></div>"
        html = (
            '<div data-e2e="dm-new-conversation-list">'
            f"{row}{img}{nick}^.^</span>{last}\U0001f525</p>{when}"
            f"{row}{img}{nick}\U0001f436</span>{last}\U0001f525</p>{when}"
            f"{row}{img}{nick}</span>{last}Shared a video</p>{when}"
            "</div>"
        )
        try:
            with sync_playwright() as pw:
                try:
                    browser = pw.chromium.launch()
                except Exception:  # noqa: BLE001
                    browser = pw.chromium.launch(
                        executable_path="/opt/pw-browsers/chromium"
                    )
                page = browser.new_page()
                page.set_content(html)
                rows = scan._read_rows(page, sel)
                browser.close()
        except Exception as exc:  # noqa: BLE001
            self.skipTest(f"no browser: {exc}")
        chats = scan.chats_from_rows(rows)
        self.assertEqual(
            [c["name"] for c in chats], ["^.^", "\U0001f436", "Unnamed chat"]
        )


class NotAChatTests(unittest.TestCase):
    def test_activity_rows_without_a_link_are_left_out(self):
        rows = [
            {"name": "You shared a video", "key": "You shared a video"},
            {"name": "You shared a video", "link": "mia", "preview": ""},
            {"name": "Kyo", "key": "Kyo"},
        ]
        names = [c["name"] for c in scan.chats_from_rows(rows)]
        self.assertEqual(names, ["@mia", "Kyo"])
        self.assertEqual(scan._snapshot(rows[:1]), [])

    def test_lone_emoji_rows_without_a_link_are_left_out(self):
        rows = [
            {"name": "\U0001f525", "key": "\U0001f525"},
            {"name": "\U0001f44d\U0001f44d", "key": "\U0001f44d\U0001f44d"},
            {"name": "\U0001f525", "link": "mia", "preview": ""},
            {"name": "Kyo", "key": "Kyo"},
        ]
        names = [c["name"] for c in scan.chats_from_rows(rows)]
        # a row with a profile link is a real chat and keeps its emoji name
        self.assertEqual(names, ["\U0001f525", "Kyo"])


LATE_NAME_PAGE = """
<div data-e2e="chat-list">
 <div data-e2e="chat-list-item"><span id="n">placeholder</span>
   <p data-e2e="chat-lastmsg">\U0001f525</p></div>
</div>
<script>
  setTimeout(() => {
    const row = document.querySelector('[data-e2e="chat-list-item"]');
    row.querySelector("#n").outerHTML =
      '<span data-e2e="chat-nickname">Dara</span>';
  }, 2500);
</script>
"""


class LateNameTests(unittest.TestCase):
    def test_waits_for_the_name_instead_of_reading_the_last_message(self):
        from playwright.sync_api import sync_playwright

        sel = scan.load_selectors()
        try:
            with sync_playwright() as pw:
                try:
                    browser = pw.chromium.launch()
                except Exception:  # noqa: BLE001
                    browser = pw.chromium.launch(
                        executable_path="/opt/pw-browsers/chromium"
                    )
                page = browser.new_page()
                page.set_content(LATE_NAME_PAGE)
                chats = scan.read_chats(page, sel)
                browser.close()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"no Chromium: {type(exc).__name__}") from exc
        self.assertEqual([c["name"] for c in chats], ["Dara"])


UNKNOWN_LABEL_PAGE = """
<div data-e2e="chat-list">
 <div data-e2e="chat-list-item"><div><b>Cyzie</b></div>
   <div>\U0001f525</div><div>· 01:13</div></div>
 <div data-e2e="chat-list-item"><div><b>M'ny</b></div>
   <div>Shared a video</div><div>· 11:02</div></div>
</div>
"""


class UnknownLabelTests(unittest.TestCase):
    def test_the_first_line_of_a_row_is_the_name_not_the_last_message(self):
        from playwright.sync_api import sync_playwright

        sel = scan.load_selectors()
        try:
            with sync_playwright() as pw:
                try:
                    browser = pw.chromium.launch()
                except Exception:  # noqa: BLE001
                    browser = pw.chromium.launch(
                        executable_path="/opt/pw-browsers/chromium"
                    )
                page = browser.new_page()
                page.set_content(UNKNOWN_LABEL_PAGE)
                chats = scan.read_chats(page, sel)
                browser.close()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"no Chromium: {type(exc).__name__}") from exc
        self.assertEqual([c["name"] for c in chats], ["Cyzie", "M'ny"])


SYSTEM_LINE = "Message request accepted. You can start chatting."


class GuessedNameTests(unittest.TestCase):
    """A row whose name was guessed from its text (no link, no @name, no name
    label) may be showing the last message, so it is not kept as a chat."""

    def tearDown(self):
        scan.LAST_STATS.clear()  # read_chats leaves it set for other test files

    def trusted(self, **kw):
        return {"name": "Mia", "link": "mia", "labeled": True, **kw}

    def guessed(self, name="Haha", **kw):
        return {"name": name, "labeled": False, "preview": "", **kw}

    def test_an_unlabeled_row_with_no_link_or_handle_is_left_out(self):
        rows = [self.trusted(), self.guessed("Haha")]
        self.assertEqual([k for k, _ in scan._snapshot(rows, True)], ["@mia"])

    def test_a_link_or_a_handle_or_a_label_each_make_a_row_trustworthy(self):
        rows = [
            self.guessed("A", link="a"),
            self.guessed("B", handle="@b"),
            self.guessed("C", labeled=True),
            self.guessed("Haha"),
        ]
        self.assertEqual([k for k, _ in scan._snapshot(rows, True)], ["@a", "@b", "C"])

    def test_the_system_line_is_never_a_name_or_a_key(self):
        row = self.guessed(SYSTEM_LINE)
        self.assertEqual(scan.display_name({**row, "avatar": "x"}), "Unnamed chat")
        self.assertFalse(scan.SYSTEM_TEXT.search("Haha"))
        for text in (SYSTEM_LINE, "message request accepted", "You can start chatting"):
            self.assertTrue(scan.SYSTEM_TEXT.search(text), text)
        keys = [k for k, _ in scan._snapshot([self.trusted(), row], True)]
        self.assertEqual(keys, ["@mia"])
        self.assertNotIn(SYSTEM_LINE, [c["name"] for c in scan.chats_from_rows([row])])

    def test_a_labeled_row_named_like_the_system_line_gets_a_placeholder(self):
        row = {"name": SYSTEM_LINE, "labeled": True, "avatar": "", "preview": ""}
        self.assertNotEqual(scan.display_name(row), SYSTEM_LINE)

    def test_nothing_trustworthy_keeps_every_row(self):
        rows = [self.guessed("Haha"), self.guessed("Kyo")]
        self.assertFalse(scan.drops_guessed(rows))
        self.assertEqual([k for k, _ in scan._snapshot(rows, True)], ["Haha", "Kyo"])

    def test_read_chats_keeps_the_trusted_row_and_counts_the_other_as_skipped(self):
        rows = [self.trusted(), self.guessed("Haha")]
        with (
            mock.patch.object(scan, "_read_settled", return_value=(rows, True)),
            mock.patch.object(scan, "_scroll_once"),
            mock.patch.object(scan, "STALL_ROUNDS", 1),
            mock.patch.object(scan, "SCROLL_WAIT_MS", 0),
        ):
            chats = scan.read_chats(object(), object())
        self.assertEqual([c["handle"] for c in chats], ["@mia"])
        self.assertEqual(scan.LAST_STATS["skipped"], 1)
        self.assertEqual(scan.LAST_STATS["rows"], 1)

    def test_read_chats_keeps_all_rows_when_none_is_trustworthy(self):
        rows = [self.guessed("Haha"), self.guessed("Kyo")]
        with (
            mock.patch.object(scan, "_read_settled", return_value=(rows, True)),
            mock.patch.object(scan, "_scroll_once"),
            mock.patch.object(scan, "STALL_ROUNDS", 1),
            mock.patch.object(scan, "SCROLL_WAIT_MS", 0),
        ):
            chats = scan.read_chats(object(), object())
        self.assertEqual([c["handle"] for c in chats], ["Haha", "Kyo"])
        self.assertEqual(scan.LAST_STATS["skipped"], 0)


class StableIdTests(unittest.TestCase):
    def test_pairs_an_at_name_with_its_number_anywhere_in_the_json(self):
        body = {
            "data": {
                "convs": [
                    {"user": {"unique_id": "Mia.R", "uid": "6812345678901"}},
                    {"user": {"uniqueId": "@sam", "userId": 4455667788}},
                    {"user": {"unique_id": "no_number"}},
                    {"user": {"unique_id": "bad", "uid": "abc"}},
                    {"user": {"unique_id": "flag", "uid": True}},
                ]
            }
        }
        self.assertEqual(
            scan.ids_from_payload(body),
            {"mia.r": "6812345678901", "sam": "4455667788"},
        )

    def test_the_first_number_for_a_name_wins_and_odd_json_is_fine(self):
        found = scan.ids_from_payload(
            [{"unique_id": "a", "uid": "11111"}, {"unique_id": "a", "uid": "22222"}]
        )
        self.assertEqual(found, {"a": "11111"})
        self.assertEqual(scan.ids_from_payload("text"), {})
        deep = cur = {}
        for _ in range(50):
            cur["x"] = {}
            cur = cur["x"]
        self.assertEqual(scan.ids_from_payload(deep), {})

    def test_a_shape_has_key_names_and_kinds_but_no_values(self):
        body = {"users": [{"uid": "123456", "nick": "Secret Name", "n": 3, "z": None}]}
        lines = scan.shape_lines(body)
        self.assertEqual(
            lines,
            {
                "users[].uid:digits",
                "users[].nick:text",
                "users[].n:number",
                "users[].z:null",
            },
        )
        self.assertNotIn("Secret", " ".join(lines))
        self.assertNotIn("123456", " ".join(lines))

    def test_chats_carry_the_number_found_by_link_or_at_name(self):
        rows = [
            {"name": "Mia", "link": "Mia.R", "handle": "", "preview": "a"},
            {"name": "Sam", "link": "", "handle": "@sam", "preview": "b"},
            {"name": "Zed", "link": "zed", "handle": "", "preview": "c"},
        ]
        ids = {"mia.r": "11111", "sam": "22222"}
        got = [c["uid"] for c in scan.chats_from_rows(rows, ids)]
        self.assertEqual(got, ["11111", "22222", ""])
        self.assertEqual([c["uid"] for c in scan.chats_from_rows(rows)], ["", "", ""])


class FakeResponse:
    def __init__(self, url, body, ctype="application/json"):
        self.url = url
        self.headers = {"content-type": ctype}
        self._body = body

    def json(self):
        if isinstance(self._body, Exception):
            raise self._body
        return self._body


class IdCollectorTests(unittest.TestCase):
    def test_collects_from_tiktok_json_only_and_survives_bad_answers(self):
        got = scan.IdCollector()
        pair = {"unique_id": "mia", "uid": "11111"}
        got.on_response(FakeResponse("https://www.tiktok.com/api/im/list", pair))
        got.on_response(
            FakeResponse("https://example.com/x", {"unique_id": "evil", "uid": "99999"})
        )
        got.on_response(FakeResponse("https://www.tiktok.com/p", pair, "text/html"))
        got.on_response(FakeResponse("https://www.tiktok.com/b", ValueError("no body")))
        self.assertEqual(got.ids, {"mia": "11111"})

    def test_writes_shapes_to_an_owner_only_file_without_values(self):
        import os
        import tempfile

        got = scan.IdCollector(shapes=True)
        got.on_response(
            FakeResponse(
                "https://www.tiktok.com/api/v2/77/list",
                {"u": {"uid": "123456", "n": "Private"}},
            )
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "shape.txt")
            got.write_shapes(path)
            text = open(path, encoding="utf-8").read()  # noqa: SIM115, PTH123
            mode = os.stat(path).st_mode & 0o777
        self.assertIn("# /api/vN/N/list", text)
        self.assertIn("u.uid:digits", text)
        self.assertNotIn("Private", text)
        self.assertNotIn("123456", text)
        if os.name == "posix":
            self.assertEqual(mode, 0o600)


def _page_run(html, action):
    """Open `html` in a real Chromium and return action(page, selectors)."""
    from playwright.sync_api import sync_playwright

    sel = scan.load_selectors()
    try:
        with sync_playwright() as pw:
            try:
                browser = pw.chromium.launch()
            except Exception:  # noqa: BLE001
                browser = pw.chromium.launch(
                    executable_path="/opt/pw-browsers/chromium"
                )
            try:
                page = browser.new_page()
                page.set_content(html)
                return action(page, sel)
            finally:
                browser.close()
    except Exception as exc:  # noqa: BLE001
        raise unittest.SkipTest(f"no Chromium: {type(exc).__name__}") from exc


class FoundCountTests(unittest.TestCase):
    def test_read_chats_reports_the_count_found_after_each_round(self):
        counts = []
        with mock.patch.object(scan, "SCROLL_WAIT_MS", 50):
            chats = _page_run(
                LAZY_PAGE,
                lambda page, sel: scan.read_chats(page, sel, None, counts.append),
            )
        self.assertGreater(len(counts), 1)
        self.assertEqual(counts, sorted(counts))  # never goes down
        self.assertTrue(all(isinstance(n, int) and n >= 0 for n in counts))
        self.assertEqual(counts[-1], len(chats))


class FakePolledPage:
    """A page whose rows change on the `change_at`-th look (None: never)."""

    def __init__(self, change_at):
        self.change_at = change_at
        self.looks = 0
        self.waited = 0

    def locator(self, _selector):
        return self

    def evaluate_all(self, _script, *_args):
        self.looks += 1
        return "a" if self.change_at is None or self.looks < self.change_at else "b"

    def wait_for_timeout(self, ms):
        self.waited += ms


class WaitForChangeTests(unittest.TestCase):
    def test_moves_on_as_soon_as_the_rows_change(self):
        page = FakePolledPage(change_at=4)
        scan._wait_for_change(page, object_with_row(), "a", 2500)
        self.assertEqual(page.waited, 4 * scan.POLL_MS)

    def test_waits_the_whole_limit_when_nothing_changes(self):
        page = FakePolledPage(change_at=None)
        scan._wait_for_change(page, object_with_row(), "a", 250)
        self.assertEqual(page.waited, 250)


def object_with_row():
    return mock.Mock(CHAT_ROW="row")


# Already at its end when it opens, and it only loads more on a scroll event: a
# scroll to the end alone changes nothing, a step back and down again does.
STUCK_AT_END_PAGE = """
<div data-e2e="chat-list" id="box" style="height:300px;overflow:auto"></div>
<script>
  const box = document.getElementById("box");
  let n = 0;
  function add(count) {
    for (let i = 0; i < count; i++, n++) {
      const d = document.createElement("div");
      d.setAttribute("data-e2e", "chat-list-item");
      d.style.height = "60px";
      d.innerHTML = '<a href="/@user' + n + '">x</a>' +
        '<span data-e2e="chat-nickname">User ' + n + '</span>';
      box.appendChild(d);
    }
  }
  add(10);
  box.scrollTop = box.scrollHeight;
  let loading = false;
  setTimeout(() => {
    box.addEventListener("scroll", () => {
      if (loading || n >= 30) return;
      if (box.scrollTop + box.clientHeight >= box.scrollHeight - 5) {
        loading = true;
        setTimeout(() => { add(10); loading = false; }, 100);
      }
    });
  }, 300);
</script>
"""


# The last row keeps changing (a clock) but no chat is ever added.
CLOCK_PAGE = """
<div data-e2e="chat-list">
  <div data-e2e="chat-list-item"><a href="/@a">x</a>
    <span data-e2e="chat-nickname">A</span><i id="t"></i></div>
</div>
<script>
  let k = 0;
  setInterval(() => { document.getElementById("t").textContent = ++k; }, 20);
</script>
"""


class StallTimeTests(unittest.TestCase):
    def test_a_changing_row_does_not_end_the_read_early(self):
        import time

        start = time.monotonic()
        with mock.patch.object(scan, "SCROLL_WAIT_MS", 300):
            _page_run(CLOCK_PAGE, lambda page, sel: scan.read_chats(page, sel))
        self.assertGreaterEqual(
            time.monotonic() - start, scan.STALL_ROUNDS * 300 / 1000
        )
        self.assertEqual(scan.LAST_STATS["stop"], "end")

    def test_end_time_covers_the_quiet_rounds_before_the_stop(self):
        with mock.patch.object(scan, "SCROLL_WAIT_MS", 300):
            _page_run(CLOCK_PAGE, lambda page, sel: scan.read_chats(page, sel))
        self.assertGreaterEqual(
            scan.LAST_STATS["times"]["end_ms"], scan.STALL_ROUNDS * 300
        )


class NudgeTests(unittest.TestCase):
    def test_a_list_stuck_at_its_end_is_nudged_into_loading_more(self):
        with mock.patch.object(scan, "SCROLL_WAIT_MS", 400):
            chats = _page_run(
                STUCK_AT_END_PAGE, lambda page, sel: scan.read_chats(page, sel)
            )
        self.assertEqual(len(chats), 30)


OWN_PAGE = """
<nav><a data-e2e="nav-profile" href="https://www.tiktok.com/@me_x.1">Profile</a></nav>
<div data-e2e="chat-list">
  <div data-e2e="chat-list-item"><a href="/@friend">x</a>
    <span data-e2e="chat-nickname">Friend</span></div>
</div>
"""

ROW_ONLY_PAGE = """
<div data-e2e="chat-list">
  <div data-e2e="chat-list-item"><a data-e2e="nav-profile" href="/@friend">x</a>
    <span data-e2e="chat-nickname">Friend</span></div>
</div>
"""


class OwnNameTests(unittest.TestCase):
    def test_the_own_at_name_is_read_from_the_nav_link(self):
        me = _page_run(OWN_PAGE, scan.read_me)
        self.assertEqual(me, "me_x.1")

    def test_a_relative_nav_link_works_too(self):
        html = OWN_PAGE.replace("https://www.tiktok.com", "")
        self.assertEqual(_page_run(html, scan.read_me), "me_x.1")

    def test_a_contacts_link_in_a_chat_row_is_not_the_own_name(self):
        self.assertEqual(_page_run(ROW_ONLY_PAGE, scan.read_me), "")

    def test_a_bad_or_missing_own_link_gives_empty(self):
        bad = (
            '<a data-e2e="nav-profile" href="/@a">x</a>',  # too short
            '<a data-e2e="nav-profile" href="/@' + "x" * 25 + '">x</a>',  # too long
            '<a data-e2e="nav-profile" href="https://evil.example/@bob">x</a>',
            '<a data-e2e="nav-profile" href="/foo">x</a>',
            "<p>no link</p>",
        )
        for html in bad:
            with self.subTest(html=html):
                self.assertEqual(_page_run(html, scan.read_me), "")

    def test_a_selectors_file_without_read_me_gives_empty(self):
        import types

        self.assertEqual(
            scan.read_me(object(), types.SimpleNamespace(CHAT_ROW="x")), ""
        )

    def test_a_page_error_gives_empty_and_a_bad_value_is_dropped(self):
        import types

        sel = types.SimpleNamespace(READ_ME="x", OWN_PROFILE_LINK="a", CHAT_ROW="r")
        boom = mock.MagicMock()
        boom.evaluate.side_effect = RuntimeError("closed")
        self.assertEqual(scan.read_me(boom, sel), "")
        for value in ("<script>", "a" * 25, 7, None, "bad name"):
            page = mock.MagicMock()
            page.evaluate.return_value = value
            with self.subTest(value=value):
                self.assertEqual(scan.read_me(page, sel), "")


class SteadierReadTests(unittest.TestCase):
    def row(self, name, **extra):
        return {"name": name, "link": "", "handle": "", "labeled": False, **extra}

    def test_a_media_word_with_no_link_is_not_a_chat(self):
        for word in ("Sticker", "[Video]", "Voice message", "mia sent a video"):
            self.assertTrue(scan.not_a_chat(self.row(word)), word)

    def test_a_contact_with_a_link_named_like_a_media_word_is_kept(self):
        self.assertFalse(scan.not_a_chat(self.row("Video", link="video_fan")))

    def test_a_real_name_is_still_a_chat(self):
        self.assertFalse(scan.not_a_chat(self.row("Sam")))

    def test_a_later_read_fills_in_a_missing_picture_and_label(self):
        kept = self.row("x", avatar="", key="@mia", link="mia")
        scan._fill_in(
            kept, self.row("Mia", avatar="https://a/b.jpg", labeled=True, link="mia")
        )
        self.assertEqual(kept["avatar"], "https://a/b.jpg")
        self.assertEqual(kept["name"], "Mia")

    def test_a_later_read_never_replaces_what_was_kept(self):
        kept = self.row("Mia", avatar="https://a/1.jpg", labeled=True)
        scan._fill_in(kept, self.row("Other", avatar="https://a/2.jpg", labeled=True))
        self.assertEqual((kept["name"], kept["avatar"]), ("Mia", "https://a/1.jpg"))

    def test_the_settle_wait_keeps_its_eight_second_limit(self):
        self.assertEqual(scan.SETTLE_WAIT_MS * scan.SETTLE_TRIES, 8000)


SLOW_PAGE = """
<div data-e2e="chat-list" id="box" style="height:200px;overflow:auto"></div>
<script>
  const box = document.getElementById("box");
  let n = 0, busy = false, batches = 0;
  function add(count) {
    for (let i = 0; i < count; i++, n++) {
      const d = document.createElement("div");
      d.setAttribute("data-e2e", "chat-list-item");
      d.style.height = "60px";
      d.innerHTML = '<a href="/@user' + n + '">x</a>' +
        '<span data-e2e="chat-nickname">User ' + n + '</span>';
      box.appendChild(d);
    }
  }
  add(10);
  box.addEventListener("scroll", () => {
    if (busy || batches >= 1) return;
    if (box.scrollTop + box.clientHeight < box.scrollHeight - 5) return;
    busy = true;
    fetch("%(url)s").then(() => { add(10); batches++; busy = false; });
  });
</script>
"""


def _slow_server(delay):
    import http.server
    import threading

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            time.sleep(delay)
            self.send_response(200)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, *_args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class FastEndTests(unittest.TestCase):
    def run_page(self, html):
        return _page_run(html, lambda page, sel: scan.read_chats(page, sel))

    def test_a_list_at_its_end_is_called_finished_in_seconds(self):
        chats = self.run_page(LAZY_PAGE)
        self.assertEqual(len(chats), 230)
        self.assertEqual(scan.LAST_STATS["stop"], "end")
        self.assertTrue(scan.LAST_STATS["fast_end"])

    def test_a_read_records_names_scroll_and_end_times(self):
        self.run_page(LAZY_PAGE)
        times = scan.LAST_STATS["times"]
        self.assertEqual(set(times), {"names_ms", "scroll_ms", "end_ms"})
        for value in times.values():
            self.assertIsInstance(value, int)
            self.assertGreaterEqual(value, 0)

    def test_a_request_still_loading_more_chats_is_waited_for(self):
        server = _slow_server(6)
        try:
            url = f"http://127.0.0.1:{server.server_address[1]}/more"
            chats = self.run_page(SLOW_PAGE % {"url": url})
        finally:
            server.shutdown()
        self.assertEqual(len(chats), 20)

    def test_a_list_that_does_not_scroll_keeps_the_slow_rule(self):
        with mock.patch.object(scan, "SCROLL_WAIT_MS", 300):
            self.run_page(SAME_NAME_PAGE)
        self.assertFalse(scan.LAST_STATS["fast_end"])
        self.assertEqual(scan.LAST_STATS["stop"], "end")

    def test_a_page_that_cannot_report_requests_keeps_the_slow_rule(self):
        self.assertFalse(scan.InFlight(object()).idle())


def _chat(i, **change):
    chat = {"handle": f"@user{i}", "name": f"User {i}", "preview": f"hi {i}"}
    return {**chat, **change, "avatar": "", "uid": ""}


def _known(count=50, streaks=()):
    top = [_chat(i) for i in range(count)]
    for entry in top:
        del entry["avatar"], entry["uid"]
    return {"top": top, "streaks": [f"@user{i}" for i in streaks]}


class QuickVerdictTests(unittest.TestCase):
    def verdict(self, chats, known=None):
        return scan.quick_verdict(chats, known or _known())

    def test_quick_verdict_stops_after_ten_matching_chats_in_a_row(self):
        self.assertEqual(self.verdict([_chat(i) for i in range(9)]), "go")
        self.assertEqual(self.verdict([_chat(i) for i in range(10)]), "stop")

    def test_quick_verdict_waits_for_every_streak_chat(self):
        known = _known(streaks=(3, 40))
        self.assertEqual(self.verdict([_chat(i) for i in range(12)], known), "go")
        self.assertEqual(self.verdict([_chat(i) for i in range(41)], known), "stop")

    def test_quick_verdict_a_changed_name_or_preview_breaks_the_run(self):
        for change in ({"name": "New"}, {"preview": "new text"}):
            with self.subTest(change=change):
                chats = [_chat(i) for i in range(9)]
                chats.append(_chat(9, **change))
                self.assertEqual(self.verdict(chats), "go")
                chats += [_chat(i) for i in range(10, 19)]
                self.assertEqual(self.verdict(chats), "go")
                chats.append(_chat(19))  # a new run of ten starts after the change
                self.assertEqual(self.verdict(chats), "stop")

    def test_quick_verdict_matches_after_the_import_clean_up(self):
        chats = [_chat(i, preview=f" hi {i} ") for i in range(10)]
        chats[0]["name"] = "  User 0 "
        self.assertEqual(self.verdict(chats), "stop")
        known = _known()
        known["top"][1]["name"] = ""  # stored under the handle
        chats = [_chat(i) for i in range(10)]
        chats[1]["name"] = "@user1"
        self.assertEqual(self.verdict(chats, known), "stop")

    def test_quick_verdict_chats_out_of_stored_order_break_the_run(self):
        chats = [_chat(i) for i in range(10)]
        chats[4], chats[5] = chats[5], chats[4]
        self.assertEqual(self.verdict(chats), "go")

    def test_quick_verdict_is_far_off_after_fifty_chats_without_a_run(self):
        chats = [_chat(i, preview="changed") for i in range(49)]
        self.assertEqual(self.verdict(chats), "go")
        self.assertEqual(self.verdict(chats + [_chat(49, preview="x")]), "far_off")

    def test_quick_verdict_reports_a_missing_top_chat(self):
        chats = [_chat(i) for i in range(1, 11)]
        self.assertEqual(self.verdict(chats), "top_missing")
        # a new chat above the stored ones is not a missing one
        chats = [_chat(99)] + [_chat(i) for i in range(10)]
        self.assertEqual(self.verdict(chats), "stop")

    def test_quick_verdict_a_same_name_or_unnamed_chat_is_unreadable(self):
        for handle in ("Team#2", scan.UNNAMED):
            with self.subTest(handle=handle):
                chats = [_chat(0), _chat(1, handle=handle)]
                self.assertEqual(self.verdict(chats), "unreadable")

    def test_quick_verdict_never_stops_with_fewer_than_ten_known_chats(self):
        known = _known(count=9)
        self.assertEqual(self.verdict([_chat(i) for i in range(9)], known), "go")
        self.assertEqual(self.verdict([_chat(i) for i in range(30)], known), "go")
        self.assertEqual(self.verdict([_chat(i) for i in range(50)], known), "far_off")


class QuickStopAtTests(unittest.TestCase):
    def test_quick_stop_at_is_where_a_quick_read_would_stop(self):
        chats = [_chat(i) for i in range(60)]
        self.assertEqual(scan.quick_stop_at(chats, _known()), 10)
        known = _known(streaks=(3, 40))
        self.assertEqual(scan.quick_stop_at(chats, known), 41)

    def test_quick_stop_at_is_none_when_an_oddity_comes_first(self):
        chats = [_chat(0), _chat(1, handle=scan.UNNAMED)]
        chats += [_chat(i) for i in range(2, 30)]
        self.assertIsNone(scan.quick_stop_at(chats, _known()))
        # ten chats in a row, but a stored top chat was never read
        chats = [_chat(i) for i in range(1, 30)]
        self.assertIsNone(scan.quick_stop_at(chats, _known()))

    def test_quick_stop_at_is_none_when_nothing_would_stop(self):
        self.assertIsNone(scan.quick_stop_at([], _known()))
        self.assertIsNone(scan.quick_stop_at([_chat(i) for i in range(9)], _known()))
        known = _known(streaks=(3, 99))  # a streak chat that is never read
        self.assertIsNone(scan.quick_stop_at([_chat(i) for i in range(40)], known))


class QuickStopAtPageTests(unittest.TestCase):
    def read(self, known, quick):
        with mock.patch.object(scan, "SCROLL_WAIT_MS", 50):
            return _page_run(
                LAZY_PAGE,
                lambda page, sel: scan.read_chats(page, sel, known=known, quick=quick),
            )

    @staticmethod
    def known():
        top = [
            {"handle": f"@user{i}", "name": f"User {i}", "preview": ""}
            for i in range(50)
        ]
        return {"top": top, "streaks": ["@user3"]}

    def test_a_full_read_given_known_records_the_stop_point(self):
        chats = self.read(self.known(), quick=False)
        self.assertEqual(len(chats), 230)
        self.assertEqual(scan.LAST_STATS["mode"], "full")
        self.assertEqual(scan.LAST_STATS["quick_stop_at"], 10)

    def test_a_read_without_known_records_no_stop_point(self):
        self.read(None, quick=False)
        self.assertNotIn("quick_stop_at", scan.LAST_STATS)

    def test_a_partial_read_records_no_stop_point(self):
        self.read(self.known(), quick=True)
        self.assertIs(scan.LAST_STATS["partial"], True)
        self.assertNotIn("quick_stop_at", scan.LAST_STATS)


class CleanKnownTests(unittest.TestCase):
    def test_clean_known_refuses_bad_shapes_and_sizes(self):
        entry = {"handle": "@a", "name": "A", "preview": ""}
        bad = (
            "x",
            5,
            [],
            {},
            {"top": [], "streaks": None},
            {"top": {}, "streaks": []},
            {"top": ["@a"], "streaks": []},
            {"top": [{**entry, "handle": ""}], "streaks": []},
            {"top": [{**entry, "handle": "h" * 201}], "streaks": []},
            {"top": [{**entry, "name": "n" * 201}], "streaks": []},
            {"top": [{**entry, "preview": "p" * 301}], "streaks": []},
            {"top": [{**entry, "name": None}], "streaks": []},
            {"top": [{"handle": "@a", "name": "A"}], "streaks": []},
            {"top": [entry] * 51, "streaks": []},
            {"top": [], "streaks": ["@a"] * 201},
            {"top": [], "streaks": [""]},
            {"top": [], "streaks": ["h" * 201]},
            {"top": [], "streaks": [7]},
        )
        for value in bad:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    scan.clean_known(value)

    def test_clean_known_keeps_good_values_and_drops_repeats(self):
        self.assertIsNone(scan.clean_known(None))
        entry = {"handle": "h" * 200, "name": "n" * 200, "preview": "p" * 300}
        second = {"handle": "@b", "name": "", "preview": "", "extra": 1}
        value = {
            "top": [entry, {**entry, "name": "other"}, second],
            "streaks": ["@a", "@a", "@b"],
            "ignored": 1,
        }
        self.assertEqual(
            scan.clean_known(value),
            {
                "top": [entry, {"handle": "@b", "name": "", "preview": ""}],
                "streaks": ["@a", "@b"],
            },
        )
        edge = {"top": [{**entry}] * 50, "streaks": ["s"] * 200}
        self.assertEqual(len(scan.clean_known(edge)["top"]), 1)


class QuickReadPageTests(unittest.TestCase):
    def read(self, html, known, quick=True):
        with mock.patch.object(scan, "SCROLL_WAIT_MS", 50):
            return _page_run(
                html,
                lambda page, sel: scan.read_chats(page, sel, known=known, quick=quick),
            )

    def test_a_quick_read_stops_early_on_a_long_list(self):
        top = [
            {"handle": f"@user{i}", "name": f"User {i}", "preview": ""}
            for i in range(50)
        ]
        chats = self.read(LAZY_PAGE, {"top": top, "streaks": ["@user3"]})
        self.assertLess(len(chats), 230)
        self.assertEqual(scan.LAST_STATS["stop"], "quick")
        self.assertEqual(scan.LAST_STATS["mode"], "quick")
        self.assertIs(scan.LAST_STATS["partial"], True)
        self.assertEqual(scan.LAST_STATS["fallback"], "")

    def test_an_unreadable_row_turns_a_quick_read_into_a_full_read(self):
        top = [{"handle": "@mia", "name": "Mia", "preview": ""}]
        chats = self.read(SAME_NAME_PAGE, {"top": top, "streaks": []})
        self.assertEqual(len(chats), 4)
        self.assertEqual(scan.LAST_STATS["mode"], "full")
        self.assertEqual(scan.LAST_STATS["fallback"], "unreadable")
        self.assertIs(scan.LAST_STATS["partial"], False)
        self.assertEqual(scan.LAST_STATS["stop"], "end")

    def test_a_read_without_known_is_a_full_read(self):
        for known, quick in ((None, False), (None, True)):
            with self.subTest(known=known, quick=quick):
                chats = self.read(SAME_NAME_PAGE, known, quick)
                self.assertEqual(len(chats), 4)
                self.assertEqual(scan.LAST_STATS["mode"], "full")
                self.assertEqual(scan.LAST_STATS["fallback"], "")
                self.assertIs(scan.LAST_STATS["partial"], False)

from pathlib import Path
from unittest import TestCase

from laptop import streak_bot as bot

IMAGES = Path("images")


def box(left, top, width=20, height=20):
    return bot.Box(left, top, width, height)


class FakeScreen:
    """A chat list: each chat has a flame at a row; clicking one moves it to the top."""

    def __init__(self, chats, *, sticker_button=True, sticker=True):
        self.chats = list(chats)  # names, top to bottom; "!x" = streak chat
        self.has_button = sticker_button
        self.has_sticker = sticker
        self.sent = []
        self.opened = None
        self.keys = []
        self.closed = False
        self.panel = False
        self.scrolls = 0

    def open(self, url):
        self.opened = url

    def wait(self, seconds):
        pass

    def _row(self, i):
        return 100 + i * 60

    def find_all(self, image):
        if image.name != "streak.png":
            return []
        return [
            box(300, self._row(i))
            for i, c in enumerate(self.chats)
            if c.startswith("!")
        ]

    def find(self, image):
        if image.name == "sticker_button.png":
            return box(500, 900) if self.has_button else None
        if image.name == "sticker.png":
            return box(520, 700) if self.has_sticker and self.panel else None
        return None

    def strip(self, area):
        index = (area.top - 100) // 60
        name = self.chats[index].lstrip("!")
        spike = ord(name[0]) % 8
        return bot.normalise([255 if j == spike else 0 for j in range(8)])

    def click(self, point):
        if point == (310, 110 + 0) or point[0] == 310:
            index = (point[1] - 110) // 60
            self.current = self.chats[index].lstrip("!")
            return
        if point == (510, 910):
            self.panel = True
        if point == (530, 710):
            self.sent.append(self.current)
            self.panel = False
            # a send moves the chat to the top
            i = [c.lstrip("!") for c in self.chats].index(self.current)
            self.chats.insert(0, self.chats.pop(i))

    def scroll(self, point, clicks):
        self.scrolls += 1

    def press(self, key):
        self.keys.append(key)
        self.panel = False

    def close_tab(self):
        self.closed = True


def run(screen, **kwargs):
    return bot.Bot(screen, IMAGES, log=lambda *_: None, **kwargs).run()


class BoxTests(TestCase):
    def test_merge_drops_overlapping_duplicates(self):
        kept = bot.merge_boxes([box(10, 10), box(12, 11), box(10, 200)])
        self.assertEqual(len(kept), 2)

    def test_merge_orders_top_to_bottom(self):
        kept = bot.merge_boxes([box(10, 200), box(10, 10)])
        self.assertEqual([b.top for b in kept], [10, 200])

    def test_name_strip_stays_on_screen(self):
        strip = box(50, 40).name_strip()
        self.assertEqual((strip.left, strip.width), (0, 50))

    def test_center(self):
        self.assertEqual(box(10, 20, 20, 10).center, (20, 25))


class FingerprintTests(TestCase):
    def test_brightness_change_is_the_same_chat(self):
        a = bot.normalise([10, 50, 10, 50])
        b = bot.normalise([40, 80, 40, 80])
        self.assertTrue(bot.same_chat(a, b))

    def test_different_names_differ(self):
        a = bot.normalise([10, 200, 10, 200])
        b = bot.normalise([200, 10, 200, 10])
        self.assertFalse(bot.same_chat(a, b))

    def test_empty_is_never_the_same(self):
        self.assertFalse(bot.same_chat((), ()))

    def test_missing_images_listed(self):
        self.assertEqual(set(bot.missing_images(Path("/nonexistent"))), set(bot.NEEDED))


class BotTests(TestCase):
    def test_sends_to_each_streak_chat_once_even_when_chats_jump_to_the_top(self):
        screen = FakeScreen(["!ann", "bob", "!cat", "!dan"])
        result = run(screen)
        self.assertEqual(sorted(screen.sent), ["ann", "cat", "dan"])
        self.assertEqual(len(result.sent), 3)
        self.assertTrue(result.ok)
        self.assertTrue(screen.closed)
        self.assertEqual(screen.opened, bot.MESSAGES_URL)

    def test_dry_run_sends_nothing(self):
        screen = FakeScreen(["!ann", "!cat"])
        result = run(screen, dry_run=True)
        self.assertEqual(screen.sent, [])
        self.assertEqual(len(result.sent), 2)

    def test_stop_before_the_start_opens_and_closes_nothing(self):
        screen = FakeScreen(["!ann"])
        result = run(screen, should_stop=lambda: True)
        self.assertEqual(result.problem, bot.STOPPED)
        self.assertIsNone(screen.opened)
        self.assertFalse(screen.closed)

    def test_stop_midway_sends_no_more_and_closes_its_tab(self):
        screen = FakeScreen(["!ann", "!cat", "!dan"])
        result = run(screen, should_stop=lambda: len(screen.sent) >= 1)
        self.assertEqual(len(screen.sent), 1)
        self.assertEqual(result.problem, bot.STOPPED)
        self.assertFalse(result.ok)
        self.assertTrue(screen.closed)

    def test_stop_after_the_sticker_is_found_does_not_click_it(self):
        screen = FakeScreen(["!ann"])
        calls = []

        def stop():
            calls.append(1)
            return (
                len(calls) >= 4
            )  # loop, _send, sticker-button path, then before click

        result = run(screen, should_stop=stop)
        self.assertEqual(screen.sent, [])
        self.assertEqual(result.problem, bot.STOPPED)

    def test_no_flame_at_all_is_a_problem(self):
        result = run(FakeScreen(["ann", "bob"]))
        self.assertIn("No streak flame", result.problem)
        self.assertFalse(result.ok)

    def test_missing_sticker_button_counts_as_failed(self):
        screen = FakeScreen(["!ann"], sticker_button=False)
        result = run(screen)
        self.assertEqual(len(result.failed), 1)
        self.assertEqual(screen.sent, [])

    def test_missing_sticker_closes_the_panel(self):
        screen = FakeScreen(["!ann"], sticker=False)
        result = run(screen)
        self.assertEqual(len(result.failed), 1)
        self.assertIn("esc", screen.keys)

    def test_stops_at_max_chats(self):
        screen = FakeScreen(["!a", "!b", "!c", "!d"])
        result = run(screen, max_chats=2)
        self.assertEqual(len(result.sent), 2)

    def test_scrolling_is_bounded(self):
        screen = FakeScreen(["!ann"])
        run(screen)
        self.assertLessEqual(screen.scrolls, bot.MAX_SCROLLS)

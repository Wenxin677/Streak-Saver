"""Keep TikTok streaks alive from your own laptop by looking at the screen.

This runs on the owner's laptop, not on the server. It opens TikTok's Messages
page in the browser you are already signed in to, finds every chat with a
streak flame by matching a picture of the flame on the screen, and for each one
clicks the chat, the sticker button and the sticker, the way you would by hand.

It needs three small pictures you cut from your own screen (see
docs/architecture/components/laptop-bot.md):

    laptop/images/streak.png          the flame next to a chat name
    laptop/images/sticker_button.png  the sticker button beside the message box
    laptop/images/sticker.png         the sticker to send

Run it with:

    uv run --group laptop python laptop/streak_bot.py --dry-run
    uv run --group laptop python laptop/streak_bot.py

Do not touch the mouse while it runs. To stop it at once, push the mouse into a
corner of the screen.
"""

import argparse
import sys
import time
import webbrowser
from dataclasses import dataclass, field
from pathlib import Path

MESSAGES_URL = "https://www.tiktok.com/messages?lang=en"
IMAGES = Path(__file__).resolve().parent / "images"
NEEDED = ("streak.png", "sticker_button.png", "sticker.png")

# How sure a match must be (0 to 1). Lower finds more, but also wrong things.
CONFIDENCE = 0.85
# How far left of the flame the chat name sits, in screen pixels. That strip is
# used to tell chats apart, because a chat jumps to the top after a send.
NAME_STRIP = 260
# Two name strips this close (average grey-level difference, 0 to 255) are the
# same chat.
SAME_CHAT = 14
MAX_CHATS = 60
MAX_SCROLLS = 15
SCROLL_STEP = -5

# Seconds to wait, generous so a slow page still keeps up.
START_DELAY = 5
PAGE_LOAD = 10
AFTER_CLICK = 2.5


@dataclass(frozen=True)
class Box:
    """A match on the screen, in screenshot pixels."""

    left: int
    top: int
    width: int
    height: int

    @property
    def center(self):
        return (self.left + self.width // 2, self.top + self.height // 2)

    def name_strip(self, strip=NAME_STRIP):
        """The area just left of the flame, where the chat's name is."""
        left = max(0, self.left - strip)
        return Box(left, self.top, self.left - left, self.height)


@dataclass
class Result:
    sent: list = field(default_factory=list)
    failed: list = field(default_factory=list)
    problem: str = ""

    @property
    def ok(self):
        return not self.problem and not self.failed


class Stopped(Exception):
    """The owner asked for the run to end (the Settings page's Stop button)."""


STOPPED = "Stopped from the Settings page."


def merge_boxes(boxes):
    """One box per flame, top to bottom.

    Picture matching reports the same flame several times, a pixel or two
    apart; any box that overlaps one already kept is dropped.
    """
    kept = []
    for box in sorted(boxes, key=lambda b: (b.top, b.left)):
        if not any(_overlaps(box, other) for other in kept):
            kept.append(box)
    return kept


def _overlaps(a, b):
    return (
        a.left < b.left + b.width
        and b.left < a.left + a.width
        and a.top < b.top + b.height
        and b.top < a.top + a.height
    )


def normalise(values):
    """Grey levels with their average taken away.

    A selected or hovered chat gets a lighter background; taking the average
    away keeps that from making the same chat look new.
    """
    values = list(values)
    if not values:
        return ()
    mean = sum(values) / len(values)
    return tuple(round(v - mean) for v in values)


def same_chat(a, b, tolerance=SAME_CHAT):
    if not a or len(a) != len(b):
        return False
    return sum(abs(x - y) for x, y in zip(a, b, strict=True)) / len(a) <= tolerance


def missing_images(folder):
    return [name for name in NEEDED if not (folder / name).is_file()]


class Bot:
    """The steps, written against a screen object so they can be tested.

    The screen gives: open(url), wait(seconds), find_all(image), find(image),
    strip(box) (a fingerprint of that area), click(point), scroll(point,
    clicks), press(key) and close_tab().
    """

    def __init__(
        self,
        screen,
        images,
        *,
        dry_run=False,
        max_chats=MAX_CHATS,
        log=print,
        should_stop=None,
    ):
        self.screen = screen
        self.images = images
        self.dry_run = dry_run
        self.max_chats = max_chats
        self.log = log
        self.should_stop = should_stop
        self._opened = False

    def _check_stop(self):
        if self.should_stop and self.should_stop():
            raise Stopped

    def run(self):
        result = Result()
        self._opened = False
        try:
            self._steps(result)
        except Stopped:
            result.problem = STOPPED
        if self._opened:  # never close a tab the bot did not open
            self.screen.close_tab()
        return result

    def _steps(self, result):
        self._check_stop()
        self.screen.open(MESSAGES_URL)
        self._opened = True
        self.screen.wait(PAGE_LOAD)
        done = []
        anchor = None
        idle_scrolls = 0
        scrolls = 0
        while len(result.sent) + len(result.failed) < self.max_chats:
            self._check_stop()
            flames = merge_boxes(self.screen.find_all(self.images / "streak.png"))
            if flames:
                anchor = flames[0].center
            target = self._next(flames, done)
            if target is None:
                if anchor is None:
                    result.problem = (
                        "No streak flame found on the screen. Is TikTok signed in "
                        "and is streak.png cut from this screen?"
                    )
                    break
                if scrolls >= MAX_SCROLLS or idle_scrolls >= 2:
                    break
                self.screen.scroll(anchor, SCROLL_STEP)
                self.screen.wait(AFTER_CLICK)
                scrolls += 1
                idle_scrolls += 1
                continue
            idle_scrolls = 0
            box, name = target
            done.append(name)
            number = len(done)
            if self._send(box):
                result.sent.append(number)
            else:
                result.failed.append(number)

    def _next(self, flames, done):
        for box in flames:
            name = self.screen.strip(box.name_strip())
            if not any(same_chat(name, seen) for seen in done):
                return box, name
        return None

    def _send(self, box):
        number = "chat at height %d" % box.top
        self._check_stop()
        self.screen.click(box.center)
        self.screen.wait(AFTER_CLICK)
        button = self.screen.find(self.images / "sticker_button.png")
        if button is None:
            self.log(f"{number}: no sticker button found, skipped")
            return False
        self.screen.click(button.center)
        self.screen.wait(AFTER_CLICK)
        sticker = self.screen.find(self.images / "sticker.png")
        if sticker is None:
            self.log(f"{number}: sticker not found in the panel, skipped")
            self.screen.press("esc")
            return False
        if self.dry_run:
            self.log(f"{number}: found everything, not sent (dry run)")
            self.screen.press("esc")
            return True
        self._check_stop()
        self.screen.click(sticker.center)
        self.screen.wait(AFTER_CLICK)
        self.log(f"{number}: sticker sent")
        return True


class RealScreen:
    """The real screen and mouse, through pyautogui.

    Screenshots on a high-resolution screen (a Mac's Retina display, Windows
    scaling above 100%) have more pixels than the mouse has positions; clicks
    are divided by that ratio.
    """

    def __init__(self, confidence=CONFIDENCE):
        import pyautogui  # noqa: PLC0415 - only on the laptop

        pyautogui.FAILSAFE = True
        pyautogui.PAUSE = 0.3
        self.gui = pyautogui
        self.confidence = confidence
        self.shot = None
        width, _ = pyautogui.size()
        self.scale = pyautogui.screenshot().width / width

    def open(self, url):
        webbrowser.open(url, new=2)

    def wait(self, seconds):
        time.sleep(seconds)

    def find_all(self, image):
        self.shot = self.gui.screenshot()
        try:
            found = self.gui.locateAll(
                str(image), self.shot, confidence=self.confidence, grayscale=True
            )
            return [
                Box(int(b.left), int(b.top), int(b.width), int(b.height)) for b in found
            ]
        except self.gui.ImageNotFoundException:
            return []

    def find(self, image):
        found = merge_boxes(self.find_all(image))
        return found[0] if found else None

    def strip(self, box):
        if self.shot is None or box.width <= 0:
            return ()
        area = self.shot.crop(
            (box.left, box.top, box.left + box.width, box.top + box.height)
        )
        return normalise(area.convert("L").resize((32, 8)).getdata())

    def _point(self, point):
        return (point[0] / self.scale, point[1] / self.scale)

    def click(self, point):
        x, y = self._point(point)
        self.gui.moveTo(x, y, duration=0.25)
        self.gui.click()

    def scroll(self, point, clicks):
        x, y = self._point(point)
        self.gui.moveTo(x, y, duration=0.25)
        self.gui.scroll(clicks)

    def press(self, key):
        self.gui.press(key)

    def close_tab(self):
        self.gui.hotkey("command" if sys.platform == "darwin" else "ctrl", "w")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="open each streak chat and the sticker panel, but send nothing",
    )
    parser.add_argument("--images", type=Path, default=IMAGES)
    parser.add_argument("--max-chats", type=int, default=MAX_CHATS)
    parser.add_argument("--confidence", type=float, default=CONFIDENCE)
    args = parser.parse_args(argv)

    missing = missing_images(args.images)
    if missing:
        print(f"Missing pictures in {args.images}: {', '.join(missing)}")
        return 2
    print(
        f"Starting in {START_DELAY} s. Hands off the mouse; a screen corner stops it."
    )
    time.sleep(START_DELAY)
    bot = Bot(
        RealScreen(args.confidence),
        args.images,
        dry_run=args.dry_run,
        max_chats=args.max_chats,
    )
    result = bot.run()
    if result.problem:
        print(result.problem)
        return 2
    print(f"Done: {len(result.sent)} sent, {len(result.failed)} skipped.")
    return 0 if result.ok else 1


if __name__ == "__main__":
    sys.exit(main())

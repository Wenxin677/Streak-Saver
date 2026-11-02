"""Reading a streak from the small badge TikTok puts beside a chat.

TikTok shows a streak as a flame and a number of days ("🔥 12"). The adapter
hands over only the text of that badge, never the whole chat row: a contact
could type "🔥 99" into a message, and that must not count as a streak.
"""

import re

FLAME = "\U0001f525"
MAX_DAYS = 9999
_BADGE = re.compile(rf"^\s*(?:{FLAME}\s*(\d{{1,4}})|(\d{{1,4}})\s*{FLAME})\s*$")


def parse_badge(text):
    """Days of streak in a badge's text; 0 if the text is not exactly a badge."""
    found = _BADGE.match(text or "")
    if not found:
        return 0
    days = int(found.group(1) or found.group(2))
    return min(days, MAX_DAYS)


_VIDEO = re.compile(r"\bvideo\b", re.IGNORECASE)


def looks_like_video(preview):
    """True when a chat's last-message line mentions a video ("[Video]",
    "sent a video"). A guess from the preview text; the owner can correct it."""
    return bool(_VIDEO.search(preview or ""))

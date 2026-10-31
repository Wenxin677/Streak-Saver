"""Turn what the owner pastes into a Playwright storage state.

Pure: no database, no logging. The pasted text is a credential, so no message
raised here ever contains any part of it.

Accepted (exactly one of):
  a) the bare `sessionid` value
  b) a cookie header string `name=value; name2=value2`, with or without `Cookie:`
  c) the Playwright session JSON that `manage.py tiktok_login` writes
"""

import re
import time

from inbox.adapters.browser import session_is_valid

MAX_PASTE_CHARS = 8 * 1024
MAX_COOKIES = 100
MAX_VALUE_CHARS = 4096
SESSION_ID = re.compile(r"^[A-Za-z0-9%._-]{20,200}$")
COOKIE_NAME = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
# Visible ASCII only: no spaces, control characters or ';' inside a value.
COOKIE_VALUE = re.compile(r"^[\x21-\x3a\x3c-\x7e]*$")
# TikTok's login cookies are HTTP-only; the rest are readable by the page.
HTTP_ONLY = frozenset(
    {"sessionid", "sessionid_ss", "sid_tt", "sid_guard", "uid_tt", "uid_tt_ss"}
)
LIFETIME_SECONDS = 400 * 24 * 3600  # far future; TikTok decides the real expiry


def parse_paste(text, now=None):
    """Return a Playwright storage state dict, or raise ValueError.

    The ValueError text is safe to show: it never repeats the pasted text.
    """
    if not isinstance(text, str):
        raise ValueError("Paste your TikTok cookie first.")
    if len(text) > MAX_PASTE_CHARS:
        raise ValueError("That is too long to be a TikTok cookie (8 KB at most).")
    text = text.strip()
    if not text:
        raise ValueError("Paste your TikTok cookie first.")
    if text.startswith("{"):
        return session_is_valid(text)  # (c) the saved session JSON
    if text[:7].lower() == "cookie:":
        text = text[7:].strip()
    if "=" not in text and ";" not in text:
        pairs = [("sessionid", text)]  # (a) just the value
    else:
        pairs = _split_header(text)
    cookies = {}
    for name, value in pairs:
        if not COOKIE_NAME.match(name):
            continue  # ignored, not an error: browsers add odd names
        if "\n" in value or "\r" in value:
            raise ValueError("A cookie value must be on one line.")
        if not value or len(value) > MAX_VALUE_CHARS or not COOKIE_VALUE.match(value):
            if name == "sessionid":
                break
            continue
        cookies[name] = value
    if len(cookies) > MAX_COOKIES:
        raise ValueError("Too many cookies in that paste.")
    value = cookies.get("sessionid")
    if value is None or not SESSION_ID.match(value):
        raise ValueError(
            "No valid sessionid found. It is 20 to 200 letters, digits and "
            "% . _ - characters."
        )
    return _state(cookies, int(now if now is not None else time.time()))


def _split_header(text):
    pairs = []
    for part in text.split(";"):
        name, sep, value = part.partition("=")
        if sep:
            pairs.append((name.strip(), value.strip()))
    return pairs


def _state(cookies, now):
    expires = now + LIFETIME_SECONDS
    return {
        "cookies": [
            {
                "name": name,
                "value": value,
                "domain": ".tiktok.com",
                "path": "/",
                "expires": expires,
                "secure": True,
                "httpOnly": name in HTTP_ONLY,
                "sameSite": "None" if name in HTTP_ONLY else "Lax",
            }
            for name, value in cookies.items()
        ],
        "origins": [],
    }


def mask(value):
    """A safe hint for a secret: only its last four characters."""
    return f"…{value[-4:]}" if isinstance(value, str) and len(value) >= 12 else ""

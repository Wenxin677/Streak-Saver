"""Slow down password guessing: a username is locked after repeated failures.

Used by both the app's log-in page and the admin's, because both go through
authenticate(). Counts live in the shared database cache (settings.CACHES).

A lock must not let a stranger keep the real owner out, so a browser that
has logged in to that username before (it holds a signed "known device"
cookie) counts its failures separately (OWASP's device-cookie pattern).
"""

import logging
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.core import signing
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.utils.crypto import constant_time_compare, salted_hmac
from django.utils.translation import gettext_lazy

from core.limits import count_in_window

MAX_FAILURES = 10
LOCK_SECONDS = 15 * 60
LOCKED_MESSAGE = gettext_lazy("Too many failed attempts. Try again in 15 minutes.")
DEVICE_COOKIE = "known_login"
DEVICE_SALT = "accounts.throttle.device"
DEVICE_MAX_AGE = timedelta(days=90)

log = logging.getLogger(__name__)


def _normal(username):
    # Case-insensitive, so "Ana" and "ana" share one counter.
    return str(username or "").strip().lower()[:150]


def _fingerprint(username):
    # The cookie holds a keyed hash, so it never shows the username itself.
    return salted_hmac(DEVICE_SALT, _normal(username)).hexdigest()


def _known_device(request, username):
    value = request.COOKIES.get(DEVICE_COOKIE) if request is not None else None
    if not value:
        return False
    try:
        saved = signing.loads(value, salt=DEVICE_SALT, max_age=DEVICE_MAX_AGE)
    except signing.BadSignature:
        return False
    return constant_time_compare(str(saved), _fingerprint(username))


def _key(request, username):
    bucket = "known" if _known_device(request, username) else "any"
    # Hashed: the typed text can hold a password or a NUL (which PostgreSQL
    # refuses), and cache warnings print keys.
    return f"login-failures:{bucket}:{_fingerprint(username)}"


def is_locked(request, username):
    return cache.get(_key(request, username), 0) >= MAX_FAILURES


def remember_device(response, username):
    """After a successful log-in: this browser now has its own counter."""
    response.set_cookie(
        DEVICE_COOKIE,
        signing.dumps(_fingerprint(username), salt=DEVICE_SALT),
        max_age=int(DEVICE_MAX_AGE.total_seconds()),
        secure=settings.SESSION_COOKIE_SECURE,
        httponly=True,
        samesite="Lax",
    )


def _record_failure(key):
    failures = count_in_window(key, LOCK_SECONDS)  # starts at the first failure
    if failures == MAX_FAILURES:
        # The username is not logged: people sometimes type a password there.
        log.warning("Log-in locked for 15 minutes after %s failures", failures)


class ThrottledModelBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None:
            username = kwargs.get(get_user_model().USERNAME_FIELD)
        key = _key(request, username)
        if cache.get(key, 0) >= MAX_FAILURES:
            # Stops every backend; authenticate() then returns None.
            raise PermissionDenied
        user = super().authenticate(request, username, password, **kwargs)
        if user is None:
            _record_failure(key)
        else:
            cache.delete(key)
        return user

"""One-at-a-time locks and windowed counters, kept in the shared cache.

settings.CACHES is a database table, so every gunicorn worker sees the same
locks and counts.
"""

from contextlib import contextmanager

from django.core.cache import cache


@contextmanager
def one_at_a_time(key, seconds):
    """Yield True if this caller got the lock, False if someone holds it.

    The lock is released on exit, or expires after `seconds` if the process
    dies first, so pick a time longer than the slowest run.
    """
    if not cache.add(key, True, seconds):
        yield False
        return
    try:
        yield True
    finally:
        cache.delete(key)


def renew(key, seconds):
    """Extend a lock this caller holds by `seconds` from now.

    A job that renews often can hold a short lock for as long as it lives; if
    the process dies, the lock lapses after `seconds` instead of the longest
    run. Does nothing if the lock already lapsed (returns False), so it never
    takes a lock someone else may hold now.
    """
    return cache.touch(key, seconds)


def count_in_window(key, seconds):
    """Add one to the counter under `key` and return the new count.

    The window starts at the first count and lasts `seconds`; the count then
    starts again from 1. Approximate under heavy concurrency (the database
    cache increments by read then write), which is fine for rate limits.
    """
    cache.add(key, 0, seconds)
    try:
        return cache.incr(key)
    except ValueError:  # expired between add and incr
        cache.set(key, 1, seconds)
        return 1

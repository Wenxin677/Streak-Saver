"""A lock that is renewed lapses soon after its holder dies."""

from contextlib import contextmanager
from datetime import timedelta
from unittest import mock

from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from core.limits import one_at_a_time, renew

DB_NOW = "django.core.cache.backends.db.tz_now"
CACHE_CLOCK = "django.core.cache.backends.base.time.time"


@contextmanager
def later(seconds):
    """Move the cache's clock forward (it reads two: when it expires, and now)."""
    when = timezone.now() + timedelta(seconds=seconds)
    with (
        mock.patch(DB_NOW, return_value=when),
        mock.patch(CACHE_CLOCK, return_value=when.timestamp()),
    ):
        yield


class RenewTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_renew_does_not_create_a_lock_that_is_gone(self):
        self.assertFalse(renew("job", 60))
        self.assertIsNone(cache.get("job"))

    def test_unrenewed_lock_lapses_and_can_be_taken(self):
        self.assertTrue(cache.add("job", True, 60))
        with later(61):
            with one_at_a_time("job", 60) as got:
                self.assertTrue(got)

    def test_renewed_lock_stays_held_past_its_first_deadline(self):
        self.assertTrue(cache.add("job", True, 60))
        with later(40):
            self.assertTrue(renew("job", 60))  # now good until 100
        with later(90):
            with one_at_a_time("job", 60) as got:
                self.assertFalse(got)
        with later(101):
            with one_at_a_time("job", 60) as got:
                self.assertTrue(got)

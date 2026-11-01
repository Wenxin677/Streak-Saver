"""The send lock is a short lease the run renews, so a dead run frees it fast."""

from contextlib import contextmanager
from datetime import timedelta
from unittest import mock

from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from inbox import checks
from inbox.adapters.fake import FakeConnector
from inbox.tests.helpers import chat, make_account
from streaks import services
from streaks.models import Schedule

DB_NOW = "django.core.cache.backends.db.tz_now"
CACHE_CLOCK = "django.core.cache.backends.base.time.time"


class LockLeaseTests(TestCase):
    def setUp(self):
        self.account = make_account()
        self.schedule = Schedule.objects.create(
            account=self.account, enabled=False, timezone="UTC"
        )
        self.key = services.lock_key(self.account)
        cache.clear()

    @contextmanager
    def after(self, seconds):
        when = timezone.now() + timedelta(seconds=seconds)
        with (
            mock.patch(DB_NOW, return_value=when),
            mock.patch(CACHE_CLOCK, return_value=when.timestamp()),
        ):
            yield

    def test_lease_is_much_shorter_than_the_longest_run(self):
        self.assertLessEqual(services.LOCK_LEASE_SECONDS, 5 * 60)
        self.assertLess(services.LOCK_LEASE_SECONDS, services.RUN_LOCK_SECONDS)

    def test_a_dead_run_frees_the_lock_after_the_lease_not_30_minutes(self):
        self.assertTrue(cache.add(self.key, True, services.LOCK_LEASE_SECONDS))
        with self.after(services.LOCK_LEASE_SECONDS - 5):
            self.assertIsNone(services.send_today(self.account, self.schedule))
        fake = FakeConnector([chat("@mia", 5)])
        with self.after(services.LOCK_LEASE_SECONDS + 5):
            made = services.send_today(self.account, self.schedule, connector=fake)
        self.assertEqual(len(made), 1)

    def test_a_live_run_renews_before_each_send_and_each_pause(self):
        fake = FakeConnector([chat("@mia", 5), chat("@leo", 2)])
        with mock.patch.object(services, "renew") as renew:
            services.send_today(
                self.account, self.schedule, connector=fake, pause=lambda: None
            )
        self.assertEqual(renew.call_count, 3)  # two sends + one pause
        renew.assert_called_with(self.key, services.LOCK_LEASE_SECONDS)

    def test_the_run_still_releases_the_lock_when_it_ends(self):
        fake = FakeConnector([chat("@mia", 5)])
        services.send_today(self.account, self.schedule, connector=fake)
        self.assertTrue(cache.add(self.key, True, 60))

    def test_test_connection_uses_the_same_lease_and_renews(self):
        with mock.patch.object(checks, "renew") as renew:
            checks.execute(self.account.pk, FakeConnector([chat("@mia", 5)]))
        renew.assert_called_once_with(self.key, checks.LOCK_LEASE_SECONDS)
        self.assertEqual(checks.LOCK_LEASE_SECONDS, services.LOCK_LEASE_SECONDS)

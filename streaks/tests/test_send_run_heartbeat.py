"""A Send now run that keeps beating is not marked failed while it sends."""

from datetime import timedelta

from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from inbox.adapters.fake import FakeConnector
from inbox.tests.helpers import chat, keep_streaks, make_account
from streaks import runs
from streaks.models import Schedule, SendRun

STOPPED = "The send stopped before it finished. Try again."


class ExpireStaleTests(TestCase):
    def setUp(self):
        self.account = make_account()
        cache.clear()

    def run_started(self, minutes):
        run = SendRun.objects.create(account=self.account)
        SendRun.objects.filter(pk=run.pk).update(
            started_at=timezone.now() - timedelta(minutes=minutes)
        )
        return run

    def beat_ago(self, run, minutes):
        stamp = (timezone.now() - timedelta(minutes=minutes)).timestamp()
        cache.set(runs.BEAT_KEY.format(run.pk), stamp, 3600)

    def status(self, run):
        return SendRun.objects.get(pk=run.pk)

    def test_recent_beat_keeps_an_old_run_running(self):
        run = self.run_started(15)
        self.beat_ago(run, 1)
        self.assertEqual(runs.latest(self.account).status, SendRun.Status.RUNNING)

    def test_no_beat_fails_with_the_existing_message(self):
        run = self.run_started(15)
        runs.latest(self.account)
        row = self.status(run)
        self.assertEqual(row.status, SendRun.Status.FAILED)
        self.assertEqual(row.summary, STOPPED)

    def test_old_beat_fails_and_clears_the_key(self):
        run = self.run_started(15)
        self.beat_ago(run, 11)
        runs.latest(self.account)
        self.assertEqual(self.status(run).status, SendRun.Status.FAILED)
        self.assertIsNone(cache.get(runs.BEAT_KEY.format(run.pk)))

    def test_past_the_ceiling_fails_even_with_a_fresh_beat(self):
        run = self.run_started(31)
        self.beat_ago(run, 0)
        runs.latest(self.account)
        self.assertEqual(self.status(run).status, SendRun.Status.FAILED)

    def test_a_young_run_is_left_alone(self):
        run = self.run_started(5)
        runs.latest(self.account)
        self.assertEqual(self.status(run).status, SendRun.Status.RUNNING)


class ExecuteBeatTests(TestCase):
    def setUp(self):
        self.account = make_account()
        Schedule.objects.create(account=self.account, enabled=False, timezone="UTC")
        cache.clear()

    def test_beats_at_start_and_before_each_pause_then_clears(self):
        run = SendRun.objects.create(account=self.account)
        key = runs.BEAT_KEY.format(run.pk)
        seen = []

        def pause():
            seen.append(cache.get(key))

        fake = FakeConnector([chat("@mia", 5), chat("@leo", 2)])
        keep_streaks(self.account, fake)
        runs.execute(run.pk, connector=fake, pause=pause)
        self.assertEqual(len(fake.sent), 2)
        self.assertTrue(seen)
        self.assertTrue(all(stamp is not None for stamp in seen))
        self.assertEqual(SendRun.objects.get(pk=run.pk).status, SendRun.Status.DONE)
        self.assertIsNone(cache.get(key))

    def test_beat_is_called_between_sends(self):
        run = SendRun.objects.create(account=self.account)
        calls = []
        original = runs.beat
        runs.beat = lambda run_id: calls.append(run_id)
        self.addCleanup(setattr, runs, "beat", original)
        fake = FakeConnector([chat("@mia", 5), chat("@leo", 2)])
        keep_streaks(self.account, fake)
        runs.execute(run.pk, connector=fake, pause=lambda: None)
        self.assertGreaterEqual(len(calls), 2)  # start + at least one pause

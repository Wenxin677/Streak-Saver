"""The cron endpoint: who may call it, what it answers, what it runs.

`cron.launcher` is replaced by a counter, so no test starts a thread; the
thread target (`cron.execute`) is called directly.
"""

from unittest import mock

from django.core.cache import cache
from django.test import Client, SimpleTestCase, TestCase, override_settings

from core.limits import one_at_a_time
from inbox.adapters.fake import FakeConnector
from inbox.tests.helpers import keep_streaks, make_account
from streaks import cron, services
from streaks.models import Schedule, Send

SECRET = "s" * 48
URL = "/streaks/cron/run/"
AUTH = {"HTTP_AUTHORIZATION": f"Bearer {SECRET}"}


class EndpointTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client(enforce_csrf_checks=True)
        self.launched = []
        patch = mock.patch.object(cron, "launcher", lambda: self.launched.append(1))
        patch.start()
        self.addCleanup(patch.stop)

    @override_settings(CRON_SECRET="")
    def test_404_when_unset(self):
        self.assertEqual(self.client.post(URL, **AUTH).status_code, 404)

    @override_settings(CRON_SECRET="short")
    def test_404_when_too_short(self):
        with self.assertLogs("streaks.cron", "WARNING"):
            res = self.client.post(URL, HTTP_AUTHORIZATION="Bearer short")
        self.assertEqual(res.status_code, 404)

    @override_settings(CRON_SECRET=SECRET, SCHEDULE_ENABLED=True)
    def test_403_without_a_valid_header(self):
        for extra in (
            {},
            {"HTTP_AUTHORIZATION": "Bearer " + "x" * 48},
            {"HTTP_AUTHORIZATION": "Bearer"},
            {"HTTP_AUTHORIZATION": "Bearer "},
            {"HTTP_AUTHORIZATION": SECRET},
        ):
            res = self.client.post(URL, **extra)
            self.assertEqual(res.status_code, 403, extra)
            self.assertEqual(res.content, b"")
        self.assertEqual(self.launched, [])

    @override_settings(CRON_SECRET=SECRET)
    def test_get_is_405(self):
        self.assertEqual(self.client.get(URL, **AUTH).status_code, 405)

    @override_settings(CRON_SECRET=SECRET, SCHEDULE_ENABLED=False)
    def test_schedule_off(self):
        res = self.client.post(URL, **AUTH)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), {"started": False, "reason": "schedule is off"})
        self.assertEqual(self.launched, [])

    @override_settings(CRON_SECRET=SECRET, SCHEDULE_ENABLED=True)
    def test_starts_once_and_ignores_csrf(self):
        make_account()
        res = self.client.post(URL, **AUTH)
        self.assertEqual(res.status_code, 202)
        self.assertEqual(res.json(), {"started": True})
        self.assertEqual(self.launched, [1])
        self.assertNotIn(b"ana", res.content)


class ExecuteTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_held_lock_means_no_run(self):
        with one_at_a_time("cron-run", 60):
            with mock.patch.object(services, "run_all") as run_all:
                cron.execute()
        run_all.assert_not_called()

    def test_runs_and_releases_the_lock(self):
        with mock.patch.object(services, "run_all") as run_all:
            cron.execute()
            cron.execute()
        self.assertEqual(run_all.call_count, 2)

    def test_a_failure_is_logged_and_releases_the_lock(self):
        with mock.patch.object(services, "run_all", side_effect=RuntimeError("x")):
            with self.assertLogs("streaks.cron", "ERROR"):
                cron.execute()
        with mock.patch.object(services, "run_all") as run_all:
            cron.execute()
        run_all.assert_called_once()

    @override_settings(TIKTOK_ADAPTER="fake")
    def test_sends_to_the_streak_chats_end_to_end(self):
        account = make_account()
        Schedule.objects.create(
            account=account, enabled=True, send_time="00:00", timezone="UTC"
        )
        keep_streaks(account, FakeConnector())
        with mock.patch.object(services, "_pause", lambda: None):
            cron.execute()
        handles = {s.conversation.handle for s in Send.objects.all()}
        self.assertEqual(handles, {"@mia", "@leo"})


class LauncherTests(SimpleTestCase):
    def test_starts_a_daemon_thread(self):
        with mock.patch.object(cron.threading, "Thread") as thread:
            cron._in_thread()
        self.assertTrue(thread.call_args.kwargs["daemon"])
        thread.return_value.start.assert_called_once()

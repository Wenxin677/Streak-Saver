import logging
from unittest import mock

from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone

from core import notify
from inbox.models import Conversation
from inbox.tests.helpers import make_account
from streaks import services
from streaks.models import Send

ON = {"TELEGRAM_BOT_TOKEN": "123:SECRET", "TELEGRAM_CHAT_ID": "42"}
DAY = "2026-10-31"


class AlertCase(TestCase):
    def setUp(self):
        cache.clear()
        self.account = make_account()
        patcher = mock.patch("core.notify.send")
        self.send = patcher.start()
        self.addCleanup(patcher.stop)

    def conversation(self, streak=0, handle="@bo"):
        return Conversation.objects.create(
            account=self.account,
            handle=handle,
            name="Bo",
            streak_days=streak,
            seen_at=timezone.now(),
        )

    def fail(self, conversation, day=DAY):
        return Send.objects.create(
            conversation=conversation, day=day, status=Send.Status.FAILED
        )

    def set_error(self, text):
        self.account.last_error = text
        self.account.save(update_fields=["last_error"])


@override_settings(**ON)
class ErrorAlertTests(AlertCase):
    def test_error_alerts_once_per_day(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.set_error("TikTok signed you out.")
        with self.captureOnCommitCallbacks(execute=True):
            self.set_error("TikTok signed you out.")
        self.send.assert_called_once_with("Streak Saver: TikTok signed you out.")

    def test_other_save_or_empty_error_does_not_alert(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.account.save()
            self.set_error("")
        self.send.assert_not_called()

    def test_uses_on_commit(self):
        with self.captureOnCommitCallbacks(execute=False) as callbacks:
            self.set_error("TikTok signed you out.")
        self.send.assert_not_called()
        self.assertEqual(len(callbacks), 1)
        callbacks[0]()
        self.send.assert_called_once()


@override_settings(**ON)
class StreakLostTests(AlertCase):
    def lose(self, conversation, to):
        conversation.streak_days = to
        with self.captureOnCommitCallbacks(execute=True):
            conversation.save()

    def test_streak_to_zero_alerts(self):
        self.lose(self.conversation(5), 0)
        self.send.assert_called_once_with("Streak lost with Bo (was 5 days).")

    def test_zero_to_zero_and_growth_do_not_alert(self):
        self.lose(self.conversation(0), 0)
        other = self.conversation(3, handle="@cy")
        self.lose(other, 4)
        self.send.assert_not_called()

    def test_creating_a_conversation_does_not_crash_or_alert(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.conversation(7)
        self.send.assert_not_called()


@override_settings(**ON)
class FailingSendTests(AlertCase):
    def test_third_failure_alerts_first_two_do_not(self):
        bo = self.conversation(2)
        for _ in range(services.MAX_TRIES - 1):
            with self.captureOnCommitCallbacks(execute=True):
                self.fail(bo)
        self.send.assert_not_called()
        with self.captureOnCommitCallbacks(execute=True):
            self.fail(bo)
        self.send.assert_called_once_with(
            f"Couldn't send to Bo {services.MAX_TRIES} times today. The streak may end."
        )

    def test_failures_on_other_days_do_not_add_up(self):
        bo = self.conversation(2)
        with self.captureOnCommitCallbacks(execute=True):
            self.fail(bo, "2026-10-29")
            self.fail(bo, "2026-10-30")
            self.fail(bo, DAY)
        self.send.assert_not_called()


class OffTests(AlertCase):
    def test_nothing_is_sent_when_unset(self):
        bo = self.conversation(3)
        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            self.set_error("TikTok signed you out.")
            bo.streak_days = 0
            bo.save()
            for _ in range(services.MAX_TRIES):
                self.fail(bo)
        self.assertEqual(callbacks, [])
        self.send.assert_not_called()

    @override_settings(TELEGRAM_BOT_TOKEN="x", TELEGRAM_CHAT_ID="")
    def test_one_setting_is_not_enough(self):
        self.assertFalse(notify.is_configured())


class NotifyTests(TestCase):
    @override_settings(**ON)
    def test_builds_url_and_form(self):
        with mock.patch("urllib.request.urlopen") as urlopen:
            self.assertTrue(notify.send("Hello & bye"))
        request = urlopen.call_args.args[0]
        self.assertEqual(urlopen.call_args.kwargs["timeout"], 10)
        self.assertEqual(
            request.full_url, "https://api.telegram.org/bot123:SECRET/sendMessage"
        )
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(
            request.data,
            b"chat_id=42&text=Hello+%26+bye&disable_web_page_preview=true",
        )

    @override_settings(**ON)
    def test_failure_returns_false_and_logs_no_secret(self):
        error = OSError("https://api.telegram.org/bot123:SECRET/sendMessage")
        with (
            mock.patch("urllib.request.urlopen", side_effect=error),
            self.assertLogs("core.notify", level=logging.WARNING) as logs,
        ):
            self.assertFalse(notify.send("x"))
        output = "\n".join(logs.output)
        self.assertIn("OSError", output)
        self.assertNotIn("SECRET", output)

    def test_unset_makes_no_call(self):
        with mock.patch("urllib.request.urlopen") as urlopen:
            self.assertFalse(notify.send("x"))
        urlopen.assert_not_called()

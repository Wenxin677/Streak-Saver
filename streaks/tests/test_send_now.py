"""Send now: the shared job, the run state, the views and the Coming soon page.

Threads: the view starts the job through `runs.launcher`. Tests replace it
(`launch_now`) with a function that runs `runs.execute` at once on a fake
connector, so every test is deterministic and nothing sleeps or waits on a
thread. The real thread launcher is only checked for starting a thread.
"""

from datetime import timedelta
from unittest import mock

from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from inbox.adapters.base import EMOJI, TikTokError
from inbox.adapters.fake import FakeConnector
from inbox.tests.helpers import PASSWORD, chat, keep_streaks, make_account
from streaks import runs, services
from streaks.models import Schedule, Send, SendRun


def fake_chats(account):
    """A fake inbox whose streak chats the owner has already ticked."""
    fake = FakeConnector([chat("@mia", 5), chat("@leo", 2), chat("@sam")])
    keep_streaks(account, fake)
    return fake


class SendTodayTests(TestCase):
    def setUp(self):
        self.account = make_account()
        # Disabled and with a send time that has not come: Send now ignores both.
        later = (timezone.now() + timedelta(hours=1)).strftime("%H:%M")
        self.schedule = Schedule.objects.create(
            account=self.account, enabled=False, send_time=later, timezone="UTC"
        )
        self.fake = fake_chats(self.account)

    def go(self):
        return services.send_today(
            self.account, self.schedule, connector=self.fake, pause=lambda: None
        )

    def test_streak_chats_only_and_ignores_time_and_enabled(self):
        made = self.go()
        self.assertEqual(sorted(s.conversation.handle for s in made), ["@leo", "@mia"])
        self.assertEqual({h for h, _, _ in self.fake.sent}, {"@mia", "@leo"})

    def test_once_per_day(self):
        self.go()
        self.assertEqual(self.go(), [])
        self.assertEqual(len(self.fake.sent), 2)

    def test_failed_chat_is_retried_up_to_the_limit(self):
        self.fake.fail_for = {"@leo"}
        for _ in range(services.MAX_TRIES):
            self.go()
        self.assertEqual(self.go(), [])
        self.assertEqual(
            Send.objects.filter(
                conversation__handle="@leo", status=Send.Status.FAILED
            ).count(),
            services.MAX_TRIES,
        )

    def test_sticker_falls_back_to_emoji_with_the_reason(self):
        self.fake.sticker_works = False
        made = self.go()
        self.assertTrue(all(s.status == Send.Status.SENT_EMOJI for s in made))
        self.assertIn("sticker", made[0].error)
        self.assertEqual({k for _, k, _ in self.fake.sent}, {EMOJI})

    def test_a_held_lock_means_no_second_run(self):
        cache.add(f"streak-run:{self.account.pk}", True, 60)
        self.assertIsNone(self.go())
        self.assertEqual(self.fake.sent, [])

    def test_the_connector_it_made_is_closed(self):
        closed = []

        class Broken(FakeConnector):
            def inbox(self):
                raise TikTokError("signed out")

            def close(self):
                closed.append(True)

        with mock.patch("streaks.services.connector_for", return_value=Broken()):
            with self.assertRaises(TikTokError):
                services.send_today(self.account, self.schedule)
        self.assertEqual(closed, [True])


class RunTests(TestCase):
    def setUp(self):
        self.account = make_account()

    def test_execute_records_a_summary(self):
        run = SendRun.objects.create(account=self.account)
        runs.execute(run.pk, connector=fake_chats(self.account), pause=lambda: None)
        run.refresh_from_db()
        self.assertEqual(run.status, SendRun.Status.DONE)
        self.assertEqual(run.summary, "2 sent, 0 as emoji, 0 failed, 0 skipped.")
        self.assertIsNotNone(run.finished_at)

    def test_second_run_the_same_day_skips_everyone(self):
        first = SendRun.objects.create(account=self.account)
        fake = fake_chats(self.account)
        runs.execute(first.pk, connector=fake, pause=lambda: None)
        second = SendRun.objects.create(account=self.account)
        runs.execute(second.pk, connector=fake, pause=lambda: None)
        second.refresh_from_db()
        self.assertEqual(second.summary, "0 sent, 0 as emoji, 0 failed, 2 skipped.")
        self.assertEqual(len(fake.sent), 2)

    def test_a_tiktok_error_fails_the_run_with_its_safe_text(self):
        class Broken(FakeConnector):
            def inbox(self):
                raise TikTokError("TikTok signed you out.")

        run = SendRun.objects.create(account=self.account)
        runs.execute(run.pk, connector=Broken())
        run.refresh_from_db()
        self.assertEqual(run.status, SendRun.Status.FAILED)
        self.assertEqual(run.summary, "TikTok signed you out.")

    def test_an_unexpected_error_shows_no_details(self):
        run = SendRun.objects.create(account=self.account)
        with mock.patch("streaks.services.send_today", side_effect=KeyError("secret")):
            runs.execute(run.pk)
        run.refresh_from_db()
        self.assertEqual(run.status, SendRun.Status.FAILED)
        self.assertNotIn("secret", run.summary)

    def test_a_stale_running_run_is_reported_failed(self):
        run = SendRun.objects.create(account=self.account)
        SendRun.objects.filter(pk=run.pk).update(
            started_at=timezone.now() - runs.STALE_AFTER - timedelta(minutes=1)
        )
        self.assertEqual(runs.latest(self.account).status, SendRun.Status.FAILED)

    def test_a_fresh_running_run_stays_running(self):
        SendRun.objects.create(account=self.account)
        self.assertTrue(runs.latest(self.account).is_running)

    def test_only_one_run_at_a_time(self):
        with mock.patch.object(runs, "launcher") as launcher:
            first, started = runs.start(self.account)
            again, started_again = runs.start(self.account)
        self.assertTrue(started)
        self.assertFalse(started_again)
        self.assertEqual(first.pk, again.pk)
        launcher.assert_called_once_with(first.pk)

    def test_the_thread_launcher_starts_a_thread(self):
        with mock.patch("streaks.runs.threading.Thread") as thread:
            runs._in_thread(7)
        thread.assert_called_once()
        thread.return_value.start.assert_called_once()


class SendNowViewTests(TestCase):
    def setUp(self):
        self.account = make_account("ana")
        self.fake = fake_chats(self.account)
        patcher = mock.patch.object(runs, "launcher", self.launch_now)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client.login(username="ana", password=PASSWORD)

    def launch_now(self, run_id):
        runs.execute(run_id, connector=self.fake, pause=lambda: None)

    def test_login_required(self):
        self.client.logout()
        for name in (
            "streaks:send_now",
            "streaks:send_status",
            "streaks:send_settings",
        ):
            self.assertEqual(self.client.post(reverse(name)).status_code, 302)
        self.assertEqual(SendRun.objects.count(), 0)

    def test_post_only(self):
        self.assertEqual(self.client.get(reverse("streaks:send_now")).status_code, 405)
        self.assertEqual(
            self.client.post(reverse("streaks:send_status")).status_code, 405
        )
        self.assertEqual(self.fake.sent, [])

    def test_post_sends_and_the_page_shows_the_result(self):
        response = self.client.post(reverse("streaks:send_now"))
        self.assertRedirects(response, reverse("home"))
        self.assertEqual(len(self.fake.sent), 2)
        body = self.client.get(reverse("home")).content.decode()
        self.assertIn("2 sent", body)
        self.assertIn("Mia", body)

    def test_htmx_post_returns_the_panel(self):
        response = self.client.post(reverse("streaks:send_now"), HTTP_HX_REQUEST="true")
        self.assertContains(response, 'id="send-panel"')
        self.assertContains(response, "Done:")

    def test_running_state_polls_and_blocks_a_second_start(self):
        SendRun.objects.create(account=self.account)  # a run in progress
        self.client.post(reverse("streaks:send_now"))
        self.assertEqual(self.fake.sent, [])
        self.assertEqual(SendRun.objects.count(), 1)
        response = self.client.get(reverse("streaks:send_status"))
        self.assertContains(response, "Sending")
        self.assertContains(response, 'hx-trigger="every 2s"')
        self.assertNotIn("HX-Refresh", response.headers)

    def test_finished_status_stops_polling_and_asks_for_a_reload(self):
        self.client.post(reverse("streaks:send_now"))
        response = self.client.get(reverse("streaks:send_status"))
        self.assertNotContains(response, "hx-trigger")
        self.assertEqual(response.headers["HX-Refresh"], "true")

    def test_failed_chat_and_error_text_are_shown(self):
        self.fake.fail_for = {"@leo"}
        self.client.post(reverse("streaks:send_now"))
        body = self.client.get(reverse("home")).content.decode()
        self.assertIn("Failed", body)
        self.assertIn("TikTok didn&#x27;t let the message through.", body)

    def test_not_connected(self):
        self.account.session = ""
        self.account.save()
        response = self.client.post(reverse("streaks:send_now"), follow=True)
        self.assertContains(response, "Connect TikTok first.")
        self.assertContains(response, reverse("inbox:connection"))
        self.assertEqual(SendRun.objects.count(), 0)

    def test_another_user_cannot_see_or_start_my_run(self):
        self.client.post(reverse("streaks:send_now"))
        make_account("bo", connected=False)
        self.client.logout()
        self.client.login(username="bo", password=PASSWORD)
        body = self.client.get(reverse("streaks:send_status")).content.decode()
        self.assertNotIn("Mia", body)
        self.assertNotIn("Done:", body)
        self.client.post(reverse("streaks:send_now"))
        self.assertEqual(SendRun.objects.count(), 1)

    def test_send_settings_save_without_the_schedule(self):
        response = self.client.post(
            reverse("streaks:send_settings"),
            {"timezone": "UTC", "kind": "emoji", "text": "❤", "emoji_fallback": ""},
        )
        self.assertRedirects(response, reverse("home"))
        schedule = Schedule.objects.get(account=self.account)
        self.assertEqual((schedule.kind, schedule.text), ("emoji", "❤"))
        self.assertFalse(schedule.emoji_fallback)
        self.assertFalse(schedule.enabled)

    def test_blank_emoji_is_refused(self):
        self.client.post(
            reverse("streaks:send_settings"), {"kind": "emoji", "text": " "}
        )
        self.assertEqual(Schedule.objects.get(account=self.account).text, "\U0001f525")

    def test_home_does_not_claim_auto_sends_when_the_schedule_is_off(self):
        Schedule.objects.create(account=self.account, enabled=True)
        body = self.client.get(reverse("home")).content.decode()
        self.assertNotIn("Auto-reply is <b>on</b>", body)
        self.assertIn("Send now", body)

    @override_settings(SCHEDULE_ENABLED=True)
    def test_home_says_on_when_the_schedule_is_enabled(self):
        Schedule.objects.create(account=self.account, enabled=True)
        body = self.client.get(reverse("home")).content.decode()
        self.assertIn("Auto-reply is <b>on</b>", body)


class ComingSoonTests(TestCase):
    form = {
        "enabled": "on",
        "send_time": "20:30",
        "timezone": "Asia/Phnom_Penh",
        "kind": "sticker",
        "text": "\U0001f525",
        "emoji_fallback": "on",
    }

    def setUp(self):
        self.account = make_account("ana")
        self.client.login(username="ana", password=PASSWORD)

    def test_default_is_off_and_the_post_is_refused(self):
        response = self.client.post(reverse("streaks:schedule"), self.form)
        self.assertRedirects(response, reverse("streaks:schedule"))
        schedule = Schedule.objects.get(account=self.account)
        self.assertFalse(schedule.enabled)
        self.assertEqual(schedule.timezone, "UTC")

    def test_page_shows_coming_soon_and_an_inert_form(self):
        body = self.client.get(reverse("streaks:schedule")).content.decode()
        self.assertIn("Coming soon", body)
        self.assertIn("Use Send now for now", body)
        self.assertIn('inert aria-hidden="true"', body)
        self.assertNotIn("style=", body)

    @override_settings(SCHEDULE_ENABLED=True)
    def test_enabled_saves_and_has_no_overlay(self):
        body = self.client.get(reverse("streaks:schedule")).content.decode()
        self.assertNotIn("Coming soon", body)
        self.assertNotIn("inert", body)
        self.client.post(reverse("streaks:schedule"), self.form)
        self.assertTrue(Schedule.objects.get(account=self.account).enabled)

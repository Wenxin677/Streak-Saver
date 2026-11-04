from datetime import timedelta
from zoneinfo import ZoneInfo

from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from inbox import services as inbox_services
from inbox.adapters.base import EMOJI, STICKER, Connector, TikTokError
from inbox.adapters.fake import FakeConnector
from inbox.models import Conversation
from inbox.tests.helpers import chat, make_account
from streaks import services
from streaks.models import Schedule, Send


def at(hour, minute=0, tz="UTC"):
    """Today at hour:minute in `tz`, as an aware time close to now so that
    the 'fresh check' window holds."""
    local = (
        timezone.now()
        .astimezone(ZoneInfo(tz))
        .replace(hour=hour, minute=minute, second=0, microsecond=0)
    )
    return local


class RunTests(TestCase):
    def setUp(self):
        self.account = make_account()
        # The default message is now the emoji; these rules are about stickers.
        self.schedule = Schedule.objects.create(
            account=self.account,
            enabled=True,
            send_time="18:00",
            timezone="UTC",
            kind=STICKER,
        )
        self.fake = FakeConnector([chat("@mia", 5), chat("@leo", 2), chat("@sam")])
        # "now" is always after the check, so the check counts as fresh.
        self.now = timezone.now()
        self.late = (
            self.now.replace(hour=19, minute=0) if self.now.hour < 19 else self.now
        )

    def run_at(self, when, **kw):
        # Freshness is judged against real time, so shift only the clock the
        # schedule reads, by moving the send time instead of the clock.
        self.schedule.send_time = when
        self.schedule.save()
        return services.run_account(
            self.account, connector=self.fake, pause=lambda: None, **kw
        )

    def test_sends_to_streak_chats_only(self):
        made = self.run_at("00:00")
        self.assertEqual(sorted(s.conversation.handle for s in made), ["@leo", "@mia"])
        self.assertEqual({h for h, _, _ in self.fake.sent}, {"@mia", "@leo"})
        self.assertTrue(all(s.status == Send.Status.SENT for s in made))

    def test_nothing_before_the_set_time(self):
        later = (timezone.now() + timedelta(hours=2)).strftime("%H:%M")
        if timezone.now().hour >= 22:  # +2h wraps past midnight
            self.skipTest("too close to midnight UTC")
        self.assertEqual(self.run_at(later), [])
        self.assertEqual(self.fake.sent, [])

    def test_disabled_schedule_sends_nothing(self):
        self.schedule.enabled = False
        self.assertEqual(self.run_at("00:00"), [])

    def test_once_per_day(self):
        self.run_at("00:00")
        self.assertEqual(self.run_at("00:00"), [])
        self.assertEqual(len(self.fake.sent), 2)

    def test_a_new_day_sends_again(self):
        self.run_at("00:00")
        Send.objects.update(day=timezone.now().date() - timedelta(days=1))
        Schedule.objects.update(last_done_day=timezone.now().date() - timedelta(days=1))
        self.assertEqual(len(self.run_at("00:00")), 2)

    def test_failed_chat_is_retried_but_only_up_to_the_limit(self):
        self.fake.fail_for = {"@leo"}
        first = self.run_at("00:00")
        self.assertEqual(sorted(s.status for s in first), ["failed", "sent"])
        for _ in range(services.MAX_TRIES - 1):
            Schedule.objects.update(last_done_day=None)
            again = self.run_at("00:00")
            self.assertEqual([s.status for s in again], ["failed"])
        Schedule.objects.update(last_done_day=None)
        self.assertEqual(self.run_at("00:00"), [])  # gave up for today
        self.assertEqual(
            Send.objects.filter(conversation__handle="@leo").count(), services.MAX_TRIES
        )

    def test_sticker_falls_back_to_the_emoji_and_says_so(self):
        self.fake.sticker_works = False
        made = self.run_at("00:00")
        self.assertTrue(all(s.status == Send.Status.SENT_EMOJI for s in made))
        self.assertIn("sticker", made[0].error)
        self.assertEqual({kind for _, kind, _ in self.fake.sent}, {EMOJI})

    def test_no_fallback_means_a_failed_send(self):
        self.fake.sticker_works = False
        self.schedule.emoji_fallback = False
        made = self.run_at("00:00")
        self.assertTrue(all(s.status == Send.Status.FAILED for s in made))
        self.assertEqual(self.fake.sent, [])

    def test_emoji_kind_sends_the_text(self):
        self.schedule.kind = EMOJI
        self.schedule.text = "❤"
        self.run_at("00:00")
        self.assertEqual({(k, t) for _, k, t in self.fake.sent}, {(EMOJI, "❤")})

    def test_a_stale_inbox_is_never_sent_from(self):
        inbox_services.check(self.account, self.fake)
        Conversation.objects.update(seen_at=timezone.now() - timedelta(hours=1))
        self.assertEqual(services.pending(self.account, timezone.now().date()), [])

    def test_failed_check_sends_nothing_and_backs_off(self):
        class Broken(Connector):
            def inbox(self):
                raise TikTokError("signed out")

        self.schedule.send_time = "00:00"
        self.schedule.save()
        self.assertEqual(services.run_account(self.account, connector=Broken()), [])
        self.account.refresh_from_db()
        self.assertEqual(self.account.last_error, "signed out")
        # Within RETRY_AFTER the runner doesn't touch TikTok again.
        self.assertEqual(
            services.run_account(self.account, connector=self.fake, pause=lambda: None),
            [],
        )
        self.assertEqual(self.fake.sent, [])

    def test_runs_in_the_schedules_own_time_zone(self):
        zone = "Pacific/Kiritimati"  # UTC+14, so the local day differs from UTC's
        self.schedule.timezone = zone
        local = services.local_now(self.schedule)
        self.schedule.send_time = (local - timedelta(minutes=5)).time()
        if local.hour == 0 and local.minute < 5:
            self.skipTest("local midnight edge")
        self.schedule.save()
        made = services.run_account(
            self.account, connector=self.fake, pause=lambda: None
        )
        self.assertEqual(made[0].day, local.date())

    def test_two_runners_do_not_send_twice(self):
        cache.add(f"streak-run:{self.account.pk}", True, 60)
        self.assertEqual(self.run_at("00:00"), [])

from datetime import date

from django.test import TestCase

from inbox.models import Conversation
from inbox.tests.helpers import chat, make_account, seed
from streaks import services
from streaks.models import Schedule, Send

DAY = date(2026, 11, 4)


class PendingTests(TestCase):
    def setUp(self):
        self.account = make_account()
        seed(self.account, [chat("@mia", 5), chat("@leo", 2), chat("@sam")])

    def handles(self, day=DAY):
        return sorted(c.handle for c in services.pending(self.account, day))

    def fail(self, handle, day=DAY):
        return Send.objects.create(
            conversation=Conversation.objects.get(handle=handle),
            day=day,
            status=Send.Status.FAILED,
        )

    def test_only_streak_chats_are_pending(self):
        self.assertEqual(self.handles(), ["@leo", "@mia"])

    def test_a_chat_sent_to_today_is_still_offered(self):
        services.record_laptop_sends(self.account, DAY, ["@mia"], [], [])
        self.assertEqual(self.handles(), ["@leo", "@mia"])

    def test_a_failed_chat_is_always_offered_again(self):
        for _ in range(services.MAX_TRIES + 1):
            self.fail("@leo")
        self.assertIn("@leo", self.handles())

    def test_a_paused_chat_is_left_out(self):
        Conversation.objects.filter(handle="@mia").update(send_paused=True)
        self.assertEqual(self.handles(), ["@leo"])

    def test_an_old_read_still_counts(self):
        Conversation.objects.update(seen_at="2026-01-01T00:00:00Z")
        self.assertEqual(self.handles(), ["@leo", "@mia"])

    def test_query_count_does_not_grow_with_the_number_of_chats(self):
        # Every tab runs pending(); two queries per chat made switching slow.
        seed(self.account, [chat(f"@c{i}", 3) for i in range(20)])
        self.fail("@leo")
        with self.assertNumQueries(1):
            services.pending(self.account, DAY)


class RecordLaptopSendsTests(TestCase):
    def setUp(self):
        self.account = make_account()
        seed(self.account, [chat("@mia", 5), chat("@leo", 2)])

    def test_logs_each_kind_with_its_status(self):
        made = services.record_laptop_sends(self.account, DAY, ["@mia"], [], ["@leo"])
        self.assertEqual(made, 2)
        statuses = {s.conversation.handle: s.status for s in Send.objects.all()}
        self.assertEqual(
            statuses, {"@mia": Send.Status.SENT, "@leo": Send.Status.FAILED}
        )

    def test_other_accounts_and_unknown_handles_are_ignored(self):
        other = make_account("bob")
        seed(other, [chat("@zed", 3)])
        made = services.record_laptop_sends(
            self.account, DAY, ["@zed", "@nobody"], [], []
        )
        self.assertEqual(made, 0)
        self.assertEqual(Send.objects.count(), 0)

    def test_the_streak_grows_only_on_the_first_good_send_of_a_day(self):
        mia = lambda: Conversation.objects.get(handle="@mia")  # noqa: E731
        services.record_laptop_sends(self.account, DAY, [], [], ["@mia"])
        self.assertEqual(mia().streak_days, 5)
        services.record_laptop_sends(self.account, DAY, ["@mia"], [], [])
        self.assertEqual(mia().streak_days, 6)
        services.record_laptop_sends(self.account, DAY, ["@mia"], [], [])
        services.record_laptop_sends(self.account, DAY, [], ["@mia"], [])
        self.assertEqual(mia().streak_days, 6)
        self.assertEqual(Send.objects.filter(conversation=mia()).count(), 4)
        services.record_laptop_sends(self.account, date(2026, 11, 5), ["@mia"], [], [])
        self.assertEqual(mia().streak_days, 7)

    def test_repeated_handles_are_logged_once(self):
        services.record_laptop_sends(self.account, DAY, ["@mia", "@mia"], [], [])
        self.assertEqual(Send.objects.count(), 1)


class ScheduleTests(TestCase):
    def test_the_send_settings_row_is_created_with_the_emoji_default(self):
        account = make_account()
        schedule = services.schedule_for(account)
        self.assertEqual(Schedule.objects.count(), 1)
        self.assertEqual((schedule.kind, schedule.text), ("emoji", "\U0001f525"))
        self.assertEqual(services.schedule_for(account).pk, schedule.pk)

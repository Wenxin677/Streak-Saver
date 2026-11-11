import datetime

from django.test import TestCase
from django.urls import reverse

from inbox.tests.helpers import PASSWORD, chat, make_account, seed
from streaks import services
from streaks.models import Schedule, Send


class StreakViewTests(TestCase):
    def setUp(self):
        self.account = make_account("ana")
        seed(self.account, [chat("@mia", 9), chat("@sam")])

    def test_login_required(self):
        for name in ("home", "inbox:connection"):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 302)

    def test_dashboard_counts_only_streak_chats(self):
        self.client.login(username="ana", password=PASSWORD)
        response = self.client.get(reverse("home"))
        self.assertEqual(response.context["total"], 1)
        self.assertEqual(response.context["replied"], 0)
        self.assertEqual(response.context["waiting"], 1)
        self.assertEqual(response.context["other_chats"], 1)
        self.assertEqual([c.name for c in response.context["top_chats"]], ["Mia"])

    def test_dashboard_has_no_configuration_or_auto_reply(self):
        self.client.login(username="ana", password=PASSWORD)
        response = self.client.get(reverse("home"))
        body = response.content.decode()
        self.assertNotIn("What to send", body)
        self.assertNotIn("Auto-reply", body)
        self.assertNotIn("Sends this week", body)
        self.assertIn("Top streaks", body)
        # One Send now button (the laptop sends), no panel at the bottom.
        self.assertNotIn('id="send-panel"', body)
        self.assertEqual(body.count("data-send-all"), 1)
        self.assertEqual(response.context["send_handles"], ["@mia"])

    def test_the_default_message_is_the_fire_emoji(self):
        self.client.login(username="ana", password=PASSWORD)
        self.client.get(reverse("home"))
        schedule = Schedule.objects.get(account=self.account)
        self.assertEqual((schedule.kind, schedule.text), ("emoji", "\U0001f525"))

    def test_the_pet_sleeps_until_something_is_sent(self):
        self.client.login(username="ana", password=PASSWORD)
        response = self.client.get(reverse("home"))
        self.assertEqual(response.context["pet_mood"], "asleep")
        self.assertEqual(response.context["chat_states"], ["wait"])
        body = response.content.decode()
        self.assertIn('data-pet data-heat="0.00"', body)
        self.assertIn("Nyro fell asleep.", body)
        self.assertNotIn("style=", body)  # the CSP blocks style attributes

    def test_the_pet_glows_when_every_streak_is_sent(self):
        mia = self.account.conversations.get(handle="@mia")
        day = services.local_now(services.schedule_for(self.account)).date()
        Send.objects.create(conversation=mia, day=day, status=Send.Status.SENT)
        self.client.login(username="ana", password=PASSWORD)
        response = self.client.get(reverse("home"))
        self.assertEqual(response.context["pet_mood"], "happy")
        self.assertEqual(response.context["top_chats"][0].today, "sent")
        self.assertIn('data-pet data-heat="1.00"', response.content.decode())


class PetMoodTests(TestCase):
    def test_mood_follows_todays_sends(self):
        self.assertEqual(services.pet_mood(3, 0), ("happy", 1.0))
        self.assertEqual(services.pet_mood(0, 3), ("asleep", 0.0))
        # No streak chats at all, or every one paused.
        self.assertEqual(services.pet_mood(0, 0), ("idle", 0.5))

    def test_some_left_is_chilly_and_never_blazing(self):
        for replied, waiting in ((1, 13), (7, 7), (13, 1)):
            mood, heat = services.pet_mood(replied, waiting)
            self.assertEqual(mood, "chilly")
            self.assertGreater(heat, 0.3)
            self.assertLess(heat, 0.75)  # the blaze starts at 0.75


class PetLevelTests(TestCase):
    def test_the_level_follows_the_best_streak(self):
        names = [
            services.pet_level(days)["name"] for days in (0, 6, 7, 29, 30, 100, 365)
        ]
        self.assertEqual(
            names, ["Spark", "Spark", "Flame", "Flame", "Blaze", "Inferno", "Legend"]
        )

    def test_it_says_how_far_the_next_level_is(self):
        level = services.pet_level(12)
        self.assertEqual(level["index"], 1)
        self.assertEqual(level["next"]["name"], "Blaze")
        self.assertEqual(level["next"]["to_go"], 18)
        self.assertEqual((level["next"]["done"], level["next"]["span"]), (5, 23))

    def test_the_top_level_has_no_next(self):
        self.assertIsNone(services.pet_level(9999)["next"])
        self.assertEqual(services.pet_level(9999)["index"], 4)


class WeekSendsTests(TestCase):
    def setUp(self):
        self.account = make_account("ana")
        seed(self.account, [chat("@mia", 9), chat("@sam", 4)])
        self.chats = list(self.account.conversations.all())
        self.today = datetime.date(2026, 11, 11)

    def send(self, who, days_ago, status=Send.Status.SENT):
        day = self.today - datetime.timedelta(days=days_ago)
        Send.objects.create(conversation=self.chats[who], day=day, status=status)

    def test_seven_days_oldest_first_ending_today(self):
        week = services.week_sends(self.chats, self.today)
        self.assertEqual(len(week), 7)
        self.assertEqual([d["today"] for d in week], [False] * 6 + [True])
        self.assertEqual(week[-1]["label"], "Wed")

    def test_counts_chats_with_a_good_send_and_scales_the_bar(self):
        self.send(0, 0)
        self.send(1, 0)
        self.send(0, 2)
        self.send(1, 2, Send.Status.FAILED)
        self.send(0, 9)  # older than the week
        week = services.week_sends(self.chats, self.today)
        self.assertEqual([d["count"] for d in week], [0, 0, 0, 0, 1, 0, 2])
        self.assertEqual([d["height"] for d in week], [0, 0, 0, 0, 2, 0, 4])

    def test_no_chats_gives_an_empty_week(self):
        week = services.week_sends([], self.today)
        self.assertEqual([d["height"] for d in week], [0] * 7)

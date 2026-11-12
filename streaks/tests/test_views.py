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
        self.assertEqual([c.face for c in response.context["faces"]], ["wait"])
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


class DashboardNeedsTests(TestCase):
    def setUp(self):
        self.account = make_account("ana")
        self.client.login(username="ana", password=PASSWORD)
        self.day = services.local_now(services.schedule_for(self.account)).date()

    def seed_chats(self, streaks):
        seed(self.account, [chat(f"@c{n}", d, name=f"C{n}") for n, d in streaks])
        return self.account.conversations

    def send(self, chat_obj):
        Send.objects.create(
            conversation=chat_obj, day=self.day, status=Send.Status.SENT
        )

    def test_faces_order_reply_owed_waiting_paused_sent(self):
        chats = self.seed_chats([(1, 50), (2, 5), (3, 9), (4, 70), (5, 30), (6, 8)])
        chats.filter(handle="@c2").update(awaiting_reply=True)
        chats.filter(handle="@c3").update(awaiting_reply=True)
        self.send(chats.get(handle="@c4"))
        chats.filter(handle="@c5").update(send_paused=True)
        response = self.client.get(reverse("home"))
        faces = response.context["faces"]
        self.assertEqual([c.name for c in faces], ["C3", "C2", "C1", "C6", "C5", "C4"])
        self.assertEqual(
            [c.face for c in faces],
            ["reply", "reply", "wait", "wait", "paused", "sent"],
        )
        self.assertEqual(response.context["faces_more"], 0)
        self.assertEqual(response.context["next_up"].name, "C3")

    def test_next_up_is_the_longest_waiting_when_no_reply_is_owed(self):
        chats = self.seed_chats([(1, 50), (2, 5), (3, 90), (4, 70)])
        self.send(chats.get(handle="@c3"))
        chats.filter(handle="@c4").update(send_paused=True)
        response = self.client.get(reverse("home"))
        self.assertEqual(response.context["next_up"].name, "C1")
        body = response.content.decode()
        self.assertIn("Not sent today", body)
        self.assertIn("1 more waiting", body)

    def test_a_single_waiting_chat_has_no_more_link(self):
        self.seed_chats([(1, 50)])
        response = self.client.get(reverse("home"))
        self.assertEqual(response.context["next_up"].name, "C1")
        self.assertNotIn("more waiting", response.content.decode())

    def test_twelve_chats_cap_the_faces_at_eight(self):
        self.seed_chats([(n, n) for n in range(1, 13)])
        response = self.client.get(reverse("home"))
        self.assertEqual(len(response.context["faces"]), 8)
        self.assertEqual(response.context["faces_more"], 4)
        body = response.content.decode()
        self.assertIn("and 4 more", body)
        self.assertIn("11 more waiting", body)
        self.assertNotIn("style=", body)

    def test_all_sent_has_no_next_up(self):
        chats = self.seed_chats([(1, 3), (2, 4)])
        for c in chats.all():
            self.send(c)
        response = self.client.get(reverse("home"))
        self.assertIsNone(response.context["next_up"])
        body = response.content.decode()
        self.assertNotIn('id="next-h"', body)
        self.assertIn("All sent", body)
        self.assertEqual([c.face for c in response.context["faces"]], ["sent"] * 2)

    def test_paused_only_has_nothing_to_send(self):
        chats = self.seed_chats([(1, 3), (2, 4)])
        chats.update(send_paused=True)
        response = self.client.get(reverse("home"))
        self.assertIsNone(response.context["next_up"])
        body = response.content.decode()
        self.assertNotIn('id="next-h"', body)
        self.assertIn("Nothing to send", body)
        self.assertIn("paused", body)

    def test_no_streaks_renders(self):
        seed(self.account, [chat("@sam")])
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.context["next_up"])
        self.assertEqual(response.context["faces"], [])
        self.assertIn("No streaks yet", response.content.decode())

    def test_not_linked_renders(self):
        other = make_account("bo", connected=False)
        self.client.logout()
        self.client.login(username="bo", password=PASSWORD)
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        body = response.content.decode()
        self.assertEqual(response.context["account"], other)
        self.assertIn("to find your streaks.", body)
        self.assertNotIn('id="next-h"', body)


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

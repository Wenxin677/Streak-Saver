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
        self.assertIn("Ember fell asleep.", body)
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

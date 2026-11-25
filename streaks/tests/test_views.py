import datetime
from unittest import mock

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
        self.assertEqual(len(response.context["week"]), 7)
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

    def test_next_up_is_the_reply_owed_chat_with_the_longest_streak(self):
        chats = self.seed_chats([(1, 50), (2, 5), (3, 9), (4, 70), (5, 30), (6, 8)])
        chats.filter(handle="@c2").update(awaiting_reply=True)
        chats.filter(handle="@c3").update(awaiting_reply=True)
        self.send(chats.get(handle="@c4"))
        chats.filter(handle="@c5").update(send_paused=True)
        response = self.client.get(reverse("home"))
        self.assertEqual(response.context["next_up"].name, "C3")
        self.assertIn("3 more waiting", response.content.decode())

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

    def test_twelve_waiting_chats_show_one_next_up_and_a_more_link(self):
        self.seed_chats([(n, n) for n in range(1, 13)])
        response = self.client.get(reverse("home"))
        body = response.content.decode()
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


class WeekTrackerTests(TestCase):
    def setUp(self):
        self.account = make_account("ana")
        seed(self.account, [chat("@mia", 9), chat("@sam", 4)])
        self.chats = list(self.account.conversations.all())
        self.today = datetime.date(2026, 11, 11)  # a Wednesday

    def send(self, who, days_ago, status=Send.Status.SENT):
        day = self.today - datetime.timedelta(days=days_ago)
        Send.objects.create(conversation=self.chats[who], day=day, status=status)

    def test_the_week_runs_monday_to_sunday_around_today(self):
        week = services.week_tracker(self.chats, self.today)
        self.assertEqual("".join(d["letter"] for d in week), "MTWTFSS")
        self.assertEqual([d["today"] for d in week], [False, False, True] + [False] * 4)
        self.assertEqual([d["future"] for d in week], [False] * 3 + [True] * 4)
        self.assertEqual(week[0]["name"], "Monday")

    def test_a_day_has_a_flame_when_any_chat_got_a_good_send(self):
        self.send(0, 2)  # Monday
        self.send(1, 2)
        self.send(1, 1, Send.Status.FAILED)  # Tuesday: a failed send does not count
        self.send(0, 3)  # last Sunday: another week
        week = services.week_tracker(self.chats, self.today)
        self.assertEqual([d["count"] for d in week], [2, 0, 0, 0, 0, 0, 0])

    def test_no_chats_gives_an_empty_week(self):
        week = services.week_tracker([], self.today)
        self.assertEqual([d["count"] for d in week], [0] * 7)


class PetLockTests(TestCase):
    def setUp(self):
        self.account = make_account("ana")
        self.client.login(username="ana", password=PASSWORD)
        self.day = services.local_now(services.schedule_for(self.account)).date()

    def seed_chats(self, count):
        seed(self.account, [chat(f"@c{n}", n + 1, name=f"C{n}") for n in range(count)])
        return self.account.conversations

    def send(self, chat_obj, status=Send.Status.SENT, day=None):
        Send.objects.create(conversation=chat_obj, day=day or self.day, status=status)

    def home(self):
        return self.client.get(reverse("home"))

    def test_locked_when_nothing_is_sent(self):
        self.seed_chats(2)
        response = self.home()
        self.assertTrue(response.context["pet_locked"])
        self.assertIn('data-locked="1"', response.content.decode())

    def test_locked_when_only_some_are_sent(self):
        chats = self.seed_chats(2)
        self.send(chats.get(handle="@c0"))
        self.assertTrue(self.home().context["pet_locked"])

    def test_unlocked_when_every_required_chat_is_sent(self):
        for c in self.seed_chats(2).all():
            self.send(c)
        response = self.home()
        self.assertFalse(response.context["pet_locked"])
        self.assertIn('data-locked="0"', response.content.decode())

    def test_a_failed_send_does_not_unlock(self):
        chats = self.seed_chats(1)
        self.send(chats.get(handle="@c0"), status=Send.Status.FAILED)
        self.assertTrue(self.home().context["pet_locked"])

    def test_a_paused_unsent_chat_does_not_block(self):
        chats = self.seed_chats(2)
        self.send(chats.get(handle="@c0"))
        chats.filter(handle="@c1").update(send_paused=True)
        self.assertFalse(self.home().context["pet_locked"])

    def test_no_streak_chats_is_not_locked(self):
        seed(self.account, [chat("@sam")])
        self.assertFalse(self.home().context["pet_locked"])

    def test_the_next_local_day_locks_again(self):
        chats = self.seed_chats(1)
        self.send(chats.get(handle="@c0"))
        self.assertFalse(self.home().context["pet_locked"])
        tomorrow = services.local_now(services.schedule_for(self.account)) + (
            datetime.timedelta(days=1)
        )
        real = services.local_now
        with mock.patch(
            "streaks.views.services.local_now",
            side_effect=lambda schedule, now=None: real(schedule, tomorrow),
        ):
            self.assertTrue(self.home().context["pet_locked"])

    def test_the_markup_keeps_the_contract_and_the_csp(self):
        self.seed_chats(1)
        body = self.home().content.decode()
        self.assertIn('data-pet data-heat="0.00"', body)
        self.assertIn("data-room", body)
        self.assertNotIn("style=", body)

    def test_act_buttons_are_disabled_only_when_locked(self):
        chats = self.seed_chats(1)
        locked = self.home().content.decode()
        for act in ("wave", "spin", "cheer"):
            self.assertIn(f'data-pet-act="{act}" disabled aria-disabled="true"', locked)
        self.send(chats.get(handle="@c0"))
        open_ = self.home().content.decode()
        self.assertNotIn("aria-disabled", open_)
        self.assertIn('data-pet-act="wave"', open_)


class RenameCardTests(TestCase):
    def setUp(self):
        self.account = make_account("ana")
        self.client.login(username="ana", password=PASSWORD)
        seed(self.account, [chat("@mia", 9, name="Mia"), chat("@sam")])
        self.account.conversations.filter(handle="@mia").update(streak_manual=True)
        seed(self.account, [chat("@mia2", name="Mia R"), chat("@sam")])
        self.new = self.account.conversations.get(handle="@mia2")
        self.old = self.account.conversations.get(handle="@mia")
        self.new.rename_of = self.old
        self.new.save()

    def test_the_dashboard_shows_the_rename_card_instead_of_next_up(self):
        page = self.client.get(reverse("home"))
        self.assertContains(page, "Same person?")
        self.assertContains(page, "Is Mia R the same person as Mia?")
        self.assertContains(page, "Their streak moves over")
        self.assertNotContains(page, 'id="next-h"')

    def test_the_rename_card_posts_back_home(self):
        body = self.client.get(reverse("home")).content.decode()
        self.assertEqual(body.count('name="back" value="home"'), 2)
        self.assertIn(reverse("inbox:confirm_rename", args=[self.new.pk]), body)

    def test_yes_merges_and_returns_to_the_dashboard(self):
        resp = self.client.post(
            reverse("inbox:confirm_rename", args=[self.new.pk]), {"back": "home"}
        )
        self.assertRedirects(resp, reverse("home"), fetch_redirect_response=False)
        kept = self.account.conversations.get(pk=self.old.pk)
        self.assertEqual((kept.handle, kept.streak_days), ("@mia2", 9))

    def test_no_dismisses_and_shows_next_up_again(self):
        resp = self.client.post(
            reverse("inbox:dismiss_rename", args=[self.new.pk]), {"back": "home"}
        )
        self.assertRedirects(resp, reverse("home"), fetch_redirect_response=False)
        page = self.client.get(reverse("home"))
        self.assertNotContains(page, "Same person?")
        self.assertContains(page, 'id="next-h"')

    def test_next_up_is_unchanged_without_suggestions(self):
        self.new.rename_of = None
        self.new.save()
        page = self.client.get(reverse("home"))
        self.assertEqual(page.context["renames"], [])
        self.assertContains(page, 'id="next-h"')

    def test_the_read_progress_bar_is_on_a_linked_dashboard_only(self):
        self.assertContains(self.client.get(reverse("home")), "data-read-progress ")
        make_account("bo", connected=False)
        self.client.login(username="bo", password=PASSWORD)
        self.assertNotContains(self.client.get(reverse("home")), "data-read-progress")

    def test_read_now_is_on_a_linked_dashboard_only(self):
        self.assertContains(self.client.get(reverse("home")), "data-read-now")
        make_account("bo", connected=False)
        self.client.login(username="bo", password=PASSWORD)
        self.assertNotContains(self.client.get(reverse("home")), "data-read-now")

    def test_back_other_than_home_is_ignored(self):
        for back in ("https://evil.example/", "/home/", "HOME"):
            resp = self.client.post(
                reverse("inbox:dismiss_rename", args=[self.new.pk]), {"back": back}
            )
            self.assertEqual(resp.url, reverse("inbox:inbox"))
            self.new.rename_of = self.old
            self.new.save()

    def test_the_names_are_escaped(self):
        self.new.name = "<b>x</b>"
        self.new.save()
        page = self.client.get(reverse("home"))
        self.assertNotContains(page, "<b>x</b>")

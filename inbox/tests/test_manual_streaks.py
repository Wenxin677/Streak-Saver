from dataclasses import replace
from datetime import date

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from inbox import services, streak
from inbox.adapters.fake import FakeConnector
from inbox.models import Conversation
from inbox.tests.helpers import chat, make_account
from streaks import services as streak_services
from streaks.models import Schedule, Send


def video_chat(handle="@mia", unread=True, preview="[Video]"):
    return replace(chat(handle), unread=unread, preview=preview)


def stored(account, handle):
    return Conversation.objects.get(account=account, handle=handle)


class LooksLikeVideoTests(TestCase):
    def test_recognises_a_video_preview(self):
        for text in ("[Video]", "Mia sent a video", "VIDEO"):
            self.assertTrue(streak.looks_like_video(text), text)

    def test_ordinary_text_is_not_a_video(self):
        for text in ("", None, "see you", "videos are fun"):
            self.assertFalse(streak.looks_like_video(text), text)


class CheckKeepsManualStreaksTests(TestCase):
    def setUp(self):
        self.account = make_account()
        services.check(self.account, FakeConnector([chat("@mia")]))
        Conversation.objects.filter(handle="@mia").update(
            streak_days=30, streak_manual=True
        )

    def test_a_check_without_a_badge_keeps_the_typed_streak(self):
        services.check(self.account, FakeConnector([chat("@mia")]))
        mia = stored(self.account, "@mia")
        self.assertEqual((mia.streak_days, mia.streak_manual), (30, True))

    def test_a_badge_from_tiktok_replaces_the_typed_streak(self):
        services.check(self.account, FakeConnector([chat("@mia", 31)]))
        mia = stored(self.account, "@mia")
        self.assertEqual((mia.streak_days, mia.streak_manual), (31, False))

    def test_a_typed_streak_survives_a_chat_missing_from_a_check(self):
        services.check(self.account, FakeConnector([chat("@sam")]))
        self.assertEqual(stored(self.account, "@mia").streak_days, 30)

    def test_a_typed_streak_makes_the_chat_due_for_a_send(self):
        services.check(self.account, FakeConnector([chat("@mia")]))
        day = date(2026, 11, 2)
        todo = streak_services.pending(self.account, day)
        self.assertEqual([c.handle for c in todo], ["@mia"])


class WaitingForReplyTests(TestCase):
    def setUp(self):
        self.account = make_account()

    def test_an_unread_video_marks_the_chat_waiting(self):
        services.check(self.account, FakeConnector([video_chat()]))
        self.assertTrue(stored(self.account, "@mia").awaiting_reply)

    def test_a_read_video_does_not_mark_it(self):
        services.check(self.account, FakeConnector([video_chat(unread=False)]))
        self.assertFalse(stored(self.account, "@mia").awaiting_reply)

    def test_a_later_check_does_not_clear_it(self):
        services.check(self.account, FakeConnector([video_chat()]))
        services.check(self.account, FakeConnector([video_chat(unread=False)]))
        self.assertTrue(stored(self.account, "@mia").awaiting_reply)

    def test_a_successful_send_clears_it(self):
        services.check(self.account, FakeConnector([video_chat()]))
        Conversation.objects.update(streak_days=5, streak_manual=True)
        schedule = Schedule.objects.create(account=self.account, timezone="UTC")
        convo = stored(self.account, "@mia")
        made = streak_services.send_one(
            schedule, FakeConnector([video_chat()]), convo, date(2026, 11, 2)
        )
        self.assertNotEqual(made.status, Send.Status.FAILED)
        self.assertFalse(stored(self.account, "@mia").awaiting_reply)

    def test_a_failed_send_keeps_it(self):
        services.check(self.account, FakeConnector([video_chat()]))
        schedule = Schedule.objects.create(account=self.account, timezone="UTC")
        convo = stored(self.account, "@mia")
        made = streak_services.send_one(
            schedule,
            FakeConnector([video_chat()], fail_for={"@mia"}),
            convo,
            date(2026, 11, 2),
        )
        self.assertEqual(made.status, Send.Status.FAILED)
        self.assertTrue(stored(self.account, "@mia").awaiting_reply)


class SetStreaksTests(TestCase):
    def setUp(self):
        self.account = make_account()
        services.check(self.account, FakeConnector([chat("@mia"), chat("@sam")]))
        self.mia = stored(self.account, "@mia")
        self.sam = stored(self.account, "@sam")
        self.client.force_login(self.account.owner)
        self.url = reverse("inbox:edit")

    def test_requires_login(self):
        self.client.logout()
        self.assertEqual(self.client.post(self.url, {}).status_code, 302)
        self.assertEqual(stored(self.account, "@mia").streak_days, 0)

    def test_page_lists_every_chat(self):
        page = self.client.get(self.url)
        self.assertContains(page, "Mia")
        self.assertContains(page, "Sam")
        self.assertContains(page, f'name="days-{self.mia.pk}"')

    def test_saves_days_group_and_waiting(self):
        response = self.client.post(
            self.url,
            {
                f"days-{self.mia.pk}": "41",
                f"group-{self.mia.pk}": "on",
                f"waiting-{self.mia.pk}": "on",
                f"days-{self.sam.pk}": "",
            },
        )
        self.assertRedirects(response, reverse("inbox:inbox"))
        mia = stored(self.account, "@mia")
        self.assertEqual(
            (mia.streak_days, mia.streak_manual, mia.is_group, mia.awaiting_reply),
            (41, True, True, True),
        )
        sam = stored(self.account, "@sam")
        self.assertEqual(
            (sam.streak_days, sam.streak_manual, sam.is_group), (0, False, False)
        )

    def test_emptying_the_days_removes_the_streak(self):
        self.client.post(self.url, {f"days-{self.mia.pk}": "9"})
        self.client.post(self.url, {f"days-{self.mia.pk}": ""})
        self.assertEqual(stored(self.account, "@mia").streak_days, 0)

    def test_waiting_needs_a_streak(self):
        self.client.post(self.url, {f"waiting-{self.sam.pk}": "on"})
        self.assertFalse(stored(self.account, "@sam").awaiting_reply)

    def test_a_bad_number_saves_nothing(self):
        for bad in ("abc", "-3", "1.5", "12345", "²", "10 000"):
            with self.subTest(bad=bad):
                response = self.client.post(
                    self.url,
                    {f"days-{self.mia.pk}": "7", f"days-{self.sam.pk}": bad},
                )
                self.assertRedirects(response, self.url)
                self.assertEqual(stored(self.account, "@mia").streak_days, 0)

    def test_another_users_chats_are_untouched(self):
        other = make_account("bo")
        services.check(other, FakeConnector([chat("@zed")]))
        zed = stored(other, "@zed")
        self.client.post(self.url, {f"days-{zed.pk}": "99"})
        self.assertEqual(stored(other, "@zed").streak_days, 0)


class ShowsStateTests(TestCase):
    def setUp(self):
        self.account = make_account()
        self.client.force_login(self.account.owner)

    def make(self, **fields):
        Conversation.objects.create(
            account=self.account,
            handle="@mia",
            name="Mia",
            seen_at=timezone.now(),
            streak_days=12,
            **fields,
        )

    def test_waiting_chat_has_a_grey_flame(self):
        self.make(awaiting_reply=True)
        page = self.client.get(reverse("inbox:inbox"))
        self.assertContains(page, 'class="flame dim"')
        self.assertContains(page, "Waiting for your reply")

    def test_answered_chat_has_a_lit_flame(self):
        self.make()
        page = self.client.get(reverse("inbox:inbox"))
        self.assertContains(page, 'class="flame"')
        self.assertNotContains(page, "flame dim")

    def test_group_chat_is_tagged(self):
        self.make(is_group=True)
        self.assertContains(self.client.get(reverse("inbox:inbox")), "Group")
        self.assertContains(self.client.get(reverse("home")), "Group")


class SettingsPageTests(TestCase):
    def test_the_page_has_the_laptop_bot_and_no_cookie_form_or_terminal_steps(self):
        account = make_account("kim", connected=False)
        self.client.force_login(account.owner)
        body = self.client.get(reverse("inbox:connection")).content.decode()
        self.assertIn('id="helper-connect"', body)
        self.assertNotIn('name="cookie"', body)
        self.assertNotIn('name="session"', body)
        self.assertNotIn("streak_bot.py --dry-run", body)
        self.assertNotIn("cookie-steps", body)
        self.assertNotIn('id="tiktok-card"', body)

    def test_a_connected_account_still_gets_test_and_disconnect(self):
        account = make_account("lou")
        self.client.force_login(account.owner)
        body = self.client.get(reverse("inbox:connection")).content.decode()
        self.assertIn('id="tiktok-card"', body)
        self.assertIn("Test connection", body)
        self.assertIn("Disconnect", body)
        self.assertNotIn("#replace", body)
        self.assertNotIn('name="cookie"', body)


class LaptopHelperCardTests(TestCase):
    def page(self):
        account = make_account("kim", connected=False)
        self.client.force_login(account.owner)
        return self.client.get(reverse("inbox:connection"))

    def test_the_card_has_both_buttons_and_the_start_command(self):
        body = self.page().content.decode()
        self.assertIn("Run on my laptop", body)
        self.assertIn("Test run (sends nothing)", body)
        self.assertIn(
            'data-start="uv run --group laptop python laptop/helper.py --site http://testserver"',
            body,
        )
        self.assertIn("Connect</button>", body)
        self.assertIn('id="helper-stop"', body)
        self.assertIn("Set up my Mac", body)
        self.assertIn("Set up my Windows PC", body)
        self.assertIn('data-site="http://testserver"', body)
        self.assertIn('data-url="http://127.0.0.1:18765"', body)
        self.assertIn("laptop/helper.py capture", body)
        self.assertIn("js/laptop.js", body)

    def test_the_script_may_reach_the_helper_and_only_it(self):
        policy = self.page().headers["Content-Security-Policy"]
        self.assertIn("connect-src 'self' http://127.0.0.1:18765", policy)
        self.assertNotIn("'unsafe-inline'", policy)

    def test_a_custom_port_changes_the_command(self):
        with override_settings(LAPTOP_HELPER_PORT=9000):
            body = self.page().content.decode()
        self.assertIn("--port 9000", body)
        self.assertIn('data-url="http://127.0.0.1:9000"', body)

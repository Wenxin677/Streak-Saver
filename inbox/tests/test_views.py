from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from inbox.tests.helpers import PASSWORD, chat, make_account, page_text, seed


class InboxViewTests(TestCase):
    def setUp(self):
        self.account = make_account("ana")
        seed(self.account, [chat("@mia", 5), chat("@sam")])

    def test_login_required(self):
        for name in ("inbox:inbox", "inbox:connection"):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 302)
            self.assertIn("/login/", response["Location"])

    def test_shows_own_chats_and_streaks(self):
        self.client.login(username="ana", password=PASSWORD)
        body = page_text(self.client.get(reverse("inbox:inbox")))
        self.assertIn("Mia", body)
        self.assertNotIn("Sam", body)
        other = page_text(self.client.get(reverse("inbox:inbox") + "?tab=other"))
        self.assertIn("Sam", other)
        self.assertNotIn("Mia", other)

    def test_the_all_tab_lists_every_chat_with_a_send_now_button(self):
        self.client.login(username="ana", password=PASSWORD)
        url = reverse("inbox:inbox") + "?tab=all"
        body = self.client.get(url).content.decode()
        self.assertIn("Mia", body)
        self.assertIn("Sam", body)
        # One Send now button for the page, not one per chat.
        self.assertEqual(body.count("data-send-all"), 1)
        self.assertNotIn("data-send-chat", body)

    def test_streak_chats_to_send_to_have_a_tick_box_others_do_not(self):
        self.client.login(username="ana", password=PASSWORD)
        body = self.client.get(reverse("inbox:inbox")).content.decode()
        self.assertEqual(body.count("data-pick-send"), 1)
        self.assertIn('value="@mia"', body)
        other = self.client.get(reverse("inbox:inbox") + "?tab=other").content.decode()
        self.assertNotIn("data-pick-send", other)

    def test_streak_and_no_streak_tabs_show_cards_the_all_tab_shows_tiles(self):
        self.client.login(username="ana", password=PASSWORD)
        base = reverse("inbox:inbox")
        for url in (base, base + "?tab=other"):
            body = self.client.get(url).content.decode()
            self.assertIn('class="chat-grid"', body)
            self.assertIn("chat-card", body)
        everything = self.client.get(base + "?tab=all").content.decode()
        self.assertNotIn("chat-card", everything)
        self.assertIn("pick-tile", everything)

    def test_the_side_column_has_a_send_panel_and_tips_for_a_linked_account(self):
        self.client.login(username="ana", password=PASSWORD)
        body = self.client.get(reverse("inbox:inbox")).content.decode()
        self.assertIn("Send with Nyro", body)
        self.assertIn("?tab=all", body)
        self.assertNotIn("scan-more", body)

    def test_settings_groups_its_options_in_boxes_and_keeps_the_helper_ids(self):
        self.client.login(username="ana", password=PASSWORD)
        body = self.client.get(reverse("inbox:connection")).content.decode()
        self.assertIn("set-card", body)
        self.assertIn("set-tile", body)
        for element_id in (
            "helper-status",
            "helper-state",
            "helper-connect",
            "helper-check",
            "helper-setup",
            "helper-run",
            "helper-test",
            "helper-stop",
            "helper-token",
            "helper-forget",
            "helper-quit",
            "autoread-toggle",
            "send-handles",
            "account-label",
        ):
            self.assertEqual(body.count(f'id="{element_id}"'), 1, element_id)
        for section in ("start", "accounts", "sending", "help", "advanced"):
            self.assertIn(f'id="set-{section}"', body)

    def test_an_unknown_tab_shows_the_streaks(self):
        self.client.login(username="ana", password=PASSWORD)
        body = page_text(self.client.get(reverse("inbox:inbox") + "?tab=zzz"))
        self.assertIn("Mia", body)
        self.assertNotIn("Sam", body)

    def test_send_now_still_lists_a_chat_sent_to_today(self):
        from streaks import services as streak_services
        from streaks.models import Send

        account = self.account
        schedule = streak_services.schedule_for(account)
        today = streak_services.local_now(schedule).date()
        mia = account.conversations.get(handle="@mia")
        self.client.login(username="ana", password=PASSWORD)
        url = reverse("inbox:inbox")
        self.assertEqual(self.client.get(url).context["send_handles"], ["@mia"])
        Send.objects.create(
            conversation=mia, day=today, status=Send.Status.SENT, streak_days=5
        )
        self.assertEqual(self.client.get(url).context["send_handles"], ["@mia"])

    def test_another_users_chats_are_never_shown(self):
        make_account("bob")
        self.client.login(username="bob", password=PASSWORD)
        body = page_text(self.client.get(reverse("inbox:inbox")))
        self.assertNotIn("Mia", body)

    def test_the_removed_cookie_and_server_routes_are_gone(self):
        self.client.login(username="ana", password=PASSWORD)
        for path in (
            "/inbox/tiktok/test/",
            "/inbox/tiktok/disconnect/",
            "/inbox/check/",
            "/streaks/send-now/",
            "/streaks/cron/run/",
        ):
            self.assertEqual(self.client.post(path).status_code, 404, path)


class ProfileCardTests(TestCase):
    def test_login_required(self):
        self.assertEqual(self.client.get(reverse("inbox:profile")).status_code, 302)

    def test_shows_only_own_numbers(self):
        account = make_account("ana")
        seed(account, [chat("@mia", 5), chat("@sam")])
        make_account("bob")
        self.client.login(username="ana", password=PASSWORD)
        body = self.client.get(reverse("inbox:profile")).content.decode()
        self.assertIn("<dd>1</dd>", body)  # streaks
        self.assertIn("<dd>2</dd>", body)  # chats
        self.client.logout()
        self.client.login(username="bob", password=PASSWORD)
        body = self.client.get(reverse("inbox:profile")).content.decode()
        self.assertNotIn("<dd>2</dd>", body)

    def test_other_pages_do_not_run_the_profile_queries(self):
        make_account("ana")
        self.client.login(username="ana", password=PASSWORD)
        with CaptureQueriesContext(connection) as q:
            self.client.get(reverse("inbox:connection"))
        self.assertFalse(any("MAX(" in x["sql"] for x in q.captured_queries))

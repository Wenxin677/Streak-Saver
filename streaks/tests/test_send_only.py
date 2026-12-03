"""Send only to the chats still waiting: a menu beside Send now and Nyro's
bubble on the dashboard. The server decides who is waiting; the page script
sends to the chosen handles (see test_send_only_browser.py)."""

from django.test import TestCase
from django.urls import reverse

from inbox.tests.helpers import PASSWORD, chat, make_account, page_text, seed
from streaks import services
from streaks.models import Send


class SendOnlyDashboardTests(TestCase):
    def setUp(self):
        self.account = make_account("ana")
        seed(self.account, [chat("@mia", 9), chat("@sam", 4), chat("@zed")])
        self.day = services.local_now(services.schedule_for(self.account)).date()
        self.client.login(username="ana", password=PASSWORD)

    def chat_named(self, handle):
        return self.account.conversations.get(handle=handle)

    def sent(self, handle):
        Send.objects.create(
            conversation=self.chat_named(handle), day=self.day, status=Send.Status.SENT
        )

    def home(self):
        return self.client.get(reverse("home"))

    def test_only_streak_chats_not_yet_sent_are_waiting(self):
        self.sent("@mia")
        response = self.home()
        self.assertEqual(response.context["waiting_handles"], ["@sam"])
        self.assertEqual(
            [c.handle for c in response.context["waiting_chats"]], ["@sam"]
        )

    def test_a_paused_chat_is_not_waiting(self):
        pause = self.chat_named("@sam")
        pause.send_paused = True
        pause.save()
        self.sent("@mia")
        self.assertEqual(self.home().context["waiting_handles"], [])

    def test_a_failed_send_still_waits(self):
        Send.objects.create(
            conversation=self.chat_named("@sam"),
            day=self.day,
            status=Send.Status.FAILED,
        )
        self.sent("@mia")
        self.assertEqual(self.home().context["waiting_handles"], ["@sam"])

    def test_waiting_chats_come_with_the_longest_streak_first(self):
        # Both are waiting; @mia has the longer streak.
        handles = self.home().context["waiting_handles"]
        self.assertEqual(handles, ["@mia", "@sam"])

    def test_the_menu_offers_each_waiting_chat_and_the_waiting_list(self):
        self.sent("@mia")
        seed(self.account, [chat("@mia", 9), chat("@sam", 4), chat("@zed", 2)])
        body = self.home().content.decode()
        self.assertIn("data-send-menu", body)
        self.assertIn('data-send-only="@sam"', body)
        self.assertIn('data-send-only="@zed"', body)
        self.assertNotIn('data-send-only="@mia"', body)
        self.assertIn('data-send-only-list="send-waiting-handles"', body)
        self.assertIn("All 2 waiting", body)

    def test_one_waiting_chat_has_no_all_waiting_item(self):
        self.sent("@mia")
        body = self.home().content.decode()
        self.assertIn('data-send-only="@sam"', body)
        self.assertNotIn('data-send-only-list="send-waiting-handles">All', body)

    def test_the_menu_lists_five_chats_and_counts_the_rest(self):
        # A read that lists only these seven; the earlier chats lose their streak.
        seed(self.account, [chat(f"@c{i}", 10 + i) for i in range(7)])
        body = self.home().content.decode()
        self.assertEqual(body.count('class="send-menu-item" data-send-only="'), 5)
        self.assertIn("and 2 more waiting", body)

    def test_nyro_names_a_single_waiting_chat_and_offers_to_send(self):
        self.sent("@mia")
        body = self.home().content.decode()
        self.assertIn("Sam is still waiting.", body)
        self.assertIn(">Send only to Sam</button>", body)
        self.assertIn('class="pet-ask"', body)
        self.assertNotIn('class="pet-say"', body)

    def test_nyro_counts_several_waiting_chats(self):
        body = self.home().content.decode()
        self.assertIn("2 chats are still waiting.", body)
        self.assertIn(">Send to the 2 waiting</button>", body)

    def test_nothing_waiting_no_menu_no_bubble_ask(self):
        self.sent("@mia")
        self.sent("@sam")
        body = self.home().content.decode()
        self.assertNotIn("data-send-menu", body)
        self.assertNotIn("data-send-only", body)
        self.assertNotIn('class="pet-ask"', body)
        self.assertIn("All safe. I&#x27;m on fire!", body.replace("'", "&#x27;"))

    def test_one_send_now_button_remains(self):
        self.assertEqual(self.home().content.decode().count("data-send-all"), 1)

    def test_every_streak_chat_is_still_in_send_now(self):
        self.sent("@mia")
        self.assertEqual(self.home().context["send_handles"], ["@mia", "@sam"])

    def test_names_are_escaped(self):
        sam = self.chat_named("@sam")
        sam.name = '<img src=x onerror="alert(1)">'
        sam.save()
        self.sent("@mia")
        body = page_text(self.home())
        self.assertNotIn("<img src=x", body)
        self.assertIn("&lt;img src=x", body)

    def test_a_handle_with_quotes_stays_inside_its_attribute(self):
        sam = self.chat_named("@sam")
        sam.handle = '@s"><b>x'
        sam.save()
        self.sent("@mia")
        body = page_text(self.home())
        self.assertNotIn('data-send-only="@s"><b>', body)

    def test_an_unlinked_account_gets_no_send_controls(self):
        other = make_account("bo", connected=False)
        self.client.login(username="bo", password=PASSWORD)
        body = self.client.get(reverse("home")).content.decode()
        self.assertNotIn("data-send-only", body)
        self.assertNotIn("data-send-menu", body)
        self.assertEqual(other.conversations.count(), 0)

    def test_no_inline_styles(self):
        body = self.home().content.decode()
        self.assertNotIn("style=", body)  # the CSP blocks style attributes

from django.test import TestCase
from django.urls import reverse

from inbox.models import Conversation
from inbox.tests.helpers import PASSWORD, chat, make_account, page_text, seed


def days(account):
    return dict(
        Conversation.objects.filter(account=account).values_list(
            "handle", "streak_days"
        )
    )


class StaleStreakTests(TestCase):
    def test_streak_chat_missing_from_next_check_is_zeroed(self):
        account = make_account()
        seed(account, [chat("@mia", 5), chat("@sam", 3)])
        before = Conversation.objects.get(handle="@mia").seen_at
        seed(account, [chat("@sam", 4)])
        self.assertEqual(days(account), {"@mia": 0, "@sam": 4})
        self.assertEqual(Conversation.objects.get(handle="@mia").seen_at, before)

    def test_present_chat_without_a_badge_is_zeroed(self):
        account = make_account()
        seed(account, [chat("@mia", 5), chat("@sam")])
        seed(account, [chat("@mia"), chat("@sam")])
        self.assertEqual(days(account), {"@mia": 0, "@sam": 0})

    def test_empty_check_changes_nothing(self):
        account = make_account()
        seed(account, [chat("@mia", 5)])
        self.assertEqual(seed(account, []), 0)
        self.assertEqual(days(account), {"@mia": 5})

    def test_other_accounts_chats_are_untouched(self):
        ana = make_account("ana")
        bob = make_account("bob")
        seed(ana, [chat("@mia", 5)])
        seed(bob, [chat("@mia", 7)])
        seed(ana, [chat("@sam", 1)])
        self.assertEqual(days(ana), {"@mia": 0, "@sam": 1})
        self.assertEqual(days(bob), {"@mia": 7})

    def test_home_no_longer_lists_the_ended_chat(self):
        account = make_account()
        seed(account, [chat("@mia", 5), chat("@sam", 3)])
        self.client.login(username="ana", password=PASSWORD)
        self.assertContains(self.client.get(reverse("home")), "Mia")
        seed(account, [chat("@sam", 3)])
        body = page_text(self.client.get(reverse("home")))
        self.assertNotIn("Mia", body)
        self.assertIn("Sam", body)

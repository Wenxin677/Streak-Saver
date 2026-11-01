from django.test import TestCase
from django.urls import reverse

from inbox import services
from inbox.adapters.fake import FakeConnector
from inbox.models import Conversation
from inbox.tests.helpers import PASSWORD, chat, make_account


def days(account):
    return dict(
        Conversation.objects.filter(account=account).values_list(
            "handle", "streak_days"
        )
    )


class StaleStreakTests(TestCase):
    def test_streak_chat_missing_from_next_check_is_zeroed(self):
        account = make_account()
        services.check(account, FakeConnector(chats=[chat("@mia", 5), chat("@sam", 3)]))
        before = Conversation.objects.get(handle="@mia").seen_at
        services.check(account, FakeConnector(chats=[chat("@sam", 4)]))
        self.assertEqual(days(account), {"@mia": 0, "@sam": 4})
        self.assertEqual(Conversation.objects.get(handle="@mia").seen_at, before)

    def test_present_chat_without_a_badge_is_zeroed(self):
        account = make_account()
        services.check(account, FakeConnector(chats=[chat("@mia", 5), chat("@sam")]))
        services.check(account, FakeConnector(chats=[chat("@mia"), chat("@sam")]))
        self.assertEqual(days(account), {"@mia": 0, "@sam": 0})

    def test_empty_check_changes_nothing(self):
        account = make_account()
        services.check(account, FakeConnector(chats=[chat("@mia", 5)]))
        self.assertEqual(services.check(account, FakeConnector(chats=[])), 0)
        self.assertEqual(days(account), {"@mia": 5})

    def test_other_accounts_chats_are_untouched(self):
        ana = make_account("ana")
        bob = make_account("bob")
        services.check(ana, FakeConnector(chats=[chat("@mia", 5)]))
        services.check(bob, FakeConnector(chats=[chat("@mia", 7)]))
        services.check(ana, FakeConnector(chats=[chat("@sam", 1)]))
        self.assertEqual(days(ana), {"@mia": 0, "@sam": 1})
        self.assertEqual(days(bob), {"@mia": 7})

    def test_home_still_lists_a_kept_chat_whose_streak_ended(self):
        account = make_account()
        services.check(account, FakeConnector(chats=[chat("@mia", 5), chat("@sam", 3)]))
        account.conversations.update(keep_alive=True)
        self.client.login(username="ana", password=PASSWORD)
        self.assertContains(self.client.get(reverse("home")), "Mia")
        services.check(account, FakeConnector(chats=[chat("@sam", 3)]))
        # The owner ticked Mia, so she stays listed; only her streak is gone.
        body = self.client.get(reverse("home")).content.decode()
        self.assertIn("Mia", body)
        self.assertIn("Sam", body)
        self.assertEqual(account.conversations.get(handle="@mia").streak_days, 0)

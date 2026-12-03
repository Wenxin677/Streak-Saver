from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from inbox import services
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


class StaleNewChatTests(TestCase):
    """New chats keyed by guessed text that a later full read no longer lists."""

    def hidden(self, account):
        return set(
            Conversation.objects.filter(account=account, removed=True).values_list(
                "handle", flat=True
            )
        )

    def start(self, account, *chats):
        seed(account, [chat("@base")])  # the first read marks nothing new
        seed(account, [chat("@base"), *chats])  # later reads mark new chats new

    def test_hides_an_unlisted_new_chat_with_no_streak_and_no_at(self):
        account = make_account()
        self.start(account, chat("Haha"))
        seed(account, [chat("@base")])
        self.assertEqual(self.hidden(account), {"Haha"})
        self.assertTrue(Conversation.objects.filter(handle="Haha").exists())

    def test_a_hidden_new_chat_comes_back_when_a_read_lists_it(self):
        account = make_account()
        self.start(account, chat("Kyo"))
        seed(account, [chat("@base")])  # a partial read hides Kyo
        self.assertEqual(self.hidden(account), {"Kyo"})
        seed(account, [chat("@base"), chat("Kyo")])
        self.assertEqual(self.hidden(account), set())

    def test_a_chat_the_owner_removed_stays_hidden_when_listed(self):
        account = make_account()
        self.start(account, chat("Kyo"))
        services.remove_chat(account, Conversation.objects.get(handle="Kyo").pk)
        seed(account, [chat("@base"), chat("Kyo")])
        self.assertEqual(self.hidden(account), {"Kyo"})

    def test_keeps_at_chats_listed_chats_and_streak_chats(self):
        account = make_account()
        self.start(account, chat("@new"), chat("Kyo"), chat("Streaky", 4))
        Conversation.objects.create(
            account=account,
            handle="Typed",
            name="Typed",
            is_new=True,
            streak_days=3,
            streak_manual=True,
            seen_at=timezone.now(),
        )
        seed(account, [chat("@base"), chat("Kyo")])
        self.assertEqual(self.hidden(account), set())

    def test_keeps_a_chat_the_owner_already_answered(self):
        account = make_account()
        self.start(account, chat("Haha"))
        Conversation.objects.filter(handle="Haha").update(is_new=False)
        seed(account, [chat("@base")])
        self.assertEqual(self.hidden(account), set())

    def test_an_empty_read_hides_nothing(self):
        account = make_account()
        self.start(account, chat("Haha"))
        seed(account, [])
        self.assertEqual(self.hidden(account), set())

    def test_other_accounts_are_untouched(self):
        ana = make_account("ana")
        bob = make_account("bob")
        self.start(ana, chat("Haha"))
        self.start(bob, chat("Haha"))
        seed(ana, [chat("@base")])
        self.assertEqual(self.hidden(ana), {"Haha"})
        self.assertEqual(self.hidden(bob), set())

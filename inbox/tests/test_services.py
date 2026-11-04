from django.test import TestCase

from inbox.models import Conversation
from inbox.tests.helpers import chat, make_account, seed


class StoreTests(TestCase):
    def test_stores_chats_and_streak_days(self):
        account = make_account()
        self.assertEqual(seed(account, [chat("@mia", 41), chat("@sam")]), 2)
        mia = Conversation.objects.get(account=account, handle="@mia")
        self.assertEqual(mia.streak_days, 41)
        self.assertEqual(Conversation.objects.get(handle="@sam").streak_days, 0)

    def test_second_read_updates_instead_of_duplicating(self):
        account = make_account()
        seed(account, [chat("@mia", 5)])
        seed(account, [chat("@mia", 6)])
        self.assertEqual(Conversation.objects.count(), 1)
        self.assertEqual(Conversation.objects.get().streak_days, 6)

    def test_a_lost_streak_goes_back_to_zero(self):
        account = make_account()
        seed(account, [chat("@mia", 5)])
        seed(account, [chat("@mia")])
        self.assertEqual(Conversation.objects.get().streak_days, 0)


class NoSavedLoginTests(TestCase):
    """The site keeps no TikTok login: no session column, no cookie handling."""

    def test_the_account_has_no_session_field(self):
        names = {f.name for f in make_account()._meta.get_fields()}
        self.assertNotIn("session", names)

    def test_a_linked_account_is_one_the_laptop_read_once(self):
        self.assertTrue(make_account("a").linked)
        self.assertFalse(make_account("b", connected=False).linked)

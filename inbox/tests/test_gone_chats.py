from dataclasses import replace

from django.test import TestCase
from django.urls import reverse

from inbox import services
from inbox.models import Conversation
from inbox.tests.helpers import PASSWORD, chat, make_account, page_text, seed


def row(account, handle):
    return Conversation.objects.get(account=account, handle=handle)


class GoneChatTests(TestCase):
    def test_chat_without_a_streak_is_hidden_on_the_first_miss(self):
        account = make_account()
        seed(account, [chat("@mia"), chat("@sam")])
        seed(account, [chat("@sam")])
        mia = row(account, "@mia")
        self.assertTrue(mia.removed)
        self.assertEqual(mia.missed_reads, 1)
        self.assertFalse(row(account, "@sam").removed)

    def test_streak_chat_survives_one_miss_and_goes_on_the_second(self):
        account = make_account()
        seed(account, [chat("@mia", 5), chat("@sam")])
        seed(account, [chat("@sam")])
        mia = row(account, "@mia")
        self.assertFalse(mia.removed)
        self.assertEqual((mia.streak_days, mia.missed_reads), (0, 1))
        seed(account, [chat("@sam")])
        mia = row(account, "@mia")
        self.assertTrue(mia.removed)
        self.assertEqual((mia.streak_days, mia.missed_reads), (0, 2))
        self.assertFalse(mia.streak_manual or mia.is_new)
        self.assertIsNone(mia.not_found_at)

    def test_manual_streak_chat_goes_on_the_second_miss(self):
        account = make_account()
        seed(account, [chat("@mia"), chat("@sam")])
        services.mark_streak(account, row(account, "@mia").pk, True)
        seed(account, [chat("@sam")])
        mia = row(account, "@mia")
        self.assertFalse(mia.removed)
        self.assertEqual((mia.streak_days, mia.streak_manual), (1, True))
        seed(account, [chat("@sam")])
        mia = row(account, "@mia")
        self.assertTrue(mia.removed)
        self.assertEqual((mia.streak_days, mia.streak_manual), (0, False))

    def test_a_read_that_lists_the_chat_resets_the_count(self):
        account = make_account()
        seed(account, [chat("@mia", 5), chat("@sam")])
        seed(account, [chat("@sam")])
        seed(account, [chat("@mia", 5), chat("@sam")])
        self.assertEqual(row(account, "@mia").missed_reads, 0)
        seed(account, [chat("@sam")])
        mia = row(account, "@mia")
        self.assertFalse(mia.removed)
        self.assertEqual(mia.missed_reads, 1)

    def test_rename_target_is_not_hidden(self):
        account = make_account()
        seed(account, [chat("@old"), chat("@sam")])
        seed(account, [chat("@sam"), chat("@new")])
        new = row(account, "@new")
        new.rename_of = row(account, "@old")
        new.save()
        seed(account, [chat("@sam"), chat("@new")])
        self.assertFalse(row(account, "@old").removed)

    def test_rename_suggestion_for_a_chat_without_a_streak_still_appears(self):
        account = make_account()
        pic = "https://p16.tiktokcdn.com/a/pic.jpg"
        old, sam = replace(chat("@old"), avatar=pic), chat("@sam")
        seed(account, [old, sam])
        new = replace(chat("@new"), avatar=pic)
        seed(account, [sam, new])
        self.assertFalse(row(account, "@old").removed)
        pairs = services.rename_suggestions(account)
        self.assertEqual([(a.handle, b.handle) for a, b in pairs], [("@old", "@new")])

    def test_listed_again_chat_comes_back(self):
        account = make_account()
        seed(account, [chat("@mia"), chat("@sam")])
        seed(account, [chat("@sam")])
        self.assertTrue(row(account, "@mia").removed)
        seed(account, [chat("@mia"), chat("@sam")])
        mia = row(account, "@mia")
        self.assertFalse(mia.removed)
        self.assertEqual(mia.missed_reads, 0)

    def test_owner_removed_chat_stays_hidden(self):
        account = make_account()
        seed(account, [chat("@mia"), chat("@sam")])
        self.assertTrue(services.remove_chat(account, row(account, "@mia").pk))
        seed(account, [chat("@mia"), chat("@sam")])
        self.assertTrue(row(account, "@mia").removed)
        seed(account, [chat("@sam")])
        seed(account, [chat("@mia"), chat("@sam")])
        mia = row(account, "@mia")
        self.assertTrue(mia.removed)
        self.assertEqual(mia.missed_reads, 0)

    def test_owner_removed_after_a_miss_is_not_restored(self):
        account = make_account()
        seed(account, [chat("@mia", 5), chat("@sam")])
        seed(account, [chat("@sam")])
        services.mark_streak(account, row(account, "@mia").pk, False)
        services.remove_chat(account, row(account, "@mia").pk)
        seed(account, [chat("@mia"), chat("@sam")])
        self.assertTrue(row(account, "@mia").removed)

    def test_empty_read_changes_nothing(self):
        account = make_account()
        seed(account, [chat("@mia", 5), chat("@sam")])
        self.assertEqual(seed(account, []), 0)
        for handle in ("@mia", "@sam"):
            self.assertFalse(row(account, handle).removed)
            self.assertEqual(row(account, handle).missed_reads, 0)
        self.assertEqual(row(account, "@mia").streak_days, 5)

    def test_other_accounts_are_untouched(self):
        ana = make_account("ana")
        bob = make_account("bob")
        seed(ana, [chat("@mia"), chat("@sam")])
        seed(bob, [chat("@mia"), chat("@sam")])
        seed(ana, [chat("@sam")])
        self.assertTrue(row(ana, "@mia").removed)
        self.assertFalse(row(bob, "@mia").removed)
        self.assertEqual(row(bob, "@mia").missed_reads, 0)

    def test_pages_no_longer_list_a_hidden_chat(self):
        account = make_account()
        seed(account, [chat("@mia", 5), chat("@sam", 3), chat("@zoe")])
        self.client.login(username="ana", password=PASSWORD)
        seed(account, [chat("@sam", 3)])
        seed(account, [chat("@sam", 3)])
        for name in ("home", "inbox:edit"):
            body = page_text(self.client.get(reverse(name), follow=True))
            self.assertNotIn("Mia", body)
            self.assertNotIn("Zoe", body)
            self.assertIn("Sam", body)

from dataclasses import replace

from django.test import TestCase

from inbox import services
from inbox.models import Conversation
from inbox.tests.helpers import chat, make_account, seed

PIC = "https://p16.tiktokcdn.com/a/pic.jpg"


def row(account, handle):
    return Conversation.objects.get(account=account, handle=handle)


def partial(account, chats, changes=None):
    return services._store(account, chats, changes, partial=True)


class PartialReadTests(TestCase):
    def setUp(self):
        self.account = make_account()

    def test_a_partial_read_hides_no_chat_without_a_streak(self):
        seed(self.account, [chat("@mia"), chat("@sam"), chat("@bo")])
        partial(self.account, [chat("@sam")])
        for handle in ("@mia", "@sam", "@bo"):
            self.assertFalse(row(self.account, handle).removed, handle)

    def test_a_partial_read_counts_no_miss_for_a_streak_chat(self):
        seed(self.account, [chat("@mia", 5), chat("@sam")])
        partial(self.account, [chat("@sam")])
        mia = row(self.account, "@mia")
        self.assertEqual((mia.streak_days, mia.missed_reads), (5, 0))
        self.assertFalse(mia.removed)

    def test_a_partial_read_never_zeroes_a_badge_streak(self):
        seed(self.account, [chat("@mia", 7), chat("@sam", 3)])
        partial(self.account, [chat("@sam", 3)])
        mia = row(self.account, "@mia")
        self.assertEqual(mia.streak_days, 7)
        self.assertFalse(mia.streak_manual)

    def test_two_partial_reads_in_a_row_hide_nothing(self):
        seed(self.account, [chat("@mia", 5), chat("@sam"), chat("@bo")])
        partial(self.account, [chat("@sam")])
        partial(self.account, [chat("@sam")])
        for handle in ("@mia", "@sam", "@bo"):
            found = row(self.account, handle)
            self.assertFalse(found.removed, handle)
            self.assertEqual(found.missed_reads, 0, handle)
        self.assertEqual(row(self.account, "@mia").streak_days, 5)

    def test_a_full_read_after_a_partial_read_hides_as_today(self):
        seed(self.account, [chat("@mia"), chat("@sam")])
        partial(self.account, [chat("@sam")])
        self.assertFalse(row(self.account, "@mia").removed)
        seed(self.account, [chat("@sam")])
        mia = row(self.account, "@mia")
        self.assertTrue(mia.removed)
        self.assertEqual(mia.missed_reads, 1)

    def test_a_partial_read_restores_a_chat_hidden_by_misses(self):
        seed(self.account, [chat("@mia"), chat("@sam")])
        seed(self.account, [chat("@sam")])
        self.assertTrue(row(self.account, "@mia").removed)
        partial(self.account, [chat("@mia")])
        mia = row(self.account, "@mia")
        self.assertFalse(mia.removed)
        self.assertEqual(mia.missed_reads, 0)

    def test_a_partial_read_keeps_an_owner_removed_chat_hidden(self):
        seed(self.account, [chat("@mia"), chat("@sam")])
        self.assertTrue(
            services.remove_chat(self.account, row(self.account, "@mia").pk)
        )
        partial(self.account, [chat("@mia"), chat("@sam")])
        self.assertTrue(row(self.account, "@mia").removed)

    def test_a_partial_read_puts_listed_chats_first_and_keeps_the_rest_in_order(self):
        seed(self.account, [chat("@a"), chat("@b"), chat("@c"), chat("@d")])
        partial(self.account, [chat("@d")])
        places = {
            c.handle: c.position
            for c in Conversation.objects.filter(account=self.account)
        }
        self.assertEqual(places["@d"], 0)
        order = sorted(places, key=places.get)
        self.assertEqual(order, ["@d", "@a", "@b", "@c"])
        self.assertEqual(len(set(places.values())), 4)

    def test_a_partial_read_makes_no_new_rename_suggestion(self):
        old, sam = replace(chat("@old"), avatar=PIC), chat("@sam")
        seed(self.account, [old, sam])
        partial(self.account, [sam, replace(chat("@new"), avatar=PIC)])
        new = row(self.account, "@new")
        self.assertIsNone(new.rename_of)
        self.assertEqual(services.rename_suggestions(self.account), [])

    def test_the_same_read_as_a_full_read_does_suggest_the_rename(self):
        old, sam = replace(chat("@old"), avatar=PIC), chat("@sam")
        seed(self.account, [old, sam])
        services._store(self.account, [sam, replace(chat("@new"), avatar=PIC)])
        self.assertEqual(
            row(self.account, "@new").rename_of_id, row(self.account, "@old").pk
        )

    def test_a_partial_read_still_marks_new_chats_and_reports_name_changes(self):
        seed(self.account, [chat("@mia", name="Mia"), chat("@sam")])
        changes = []
        partial(
            self.account,
            [chat("@mia", name="Mia R"), chat("@new")],
            changes,
        )
        self.assertTrue(row(self.account, "@new").is_new)
        self.assertFalse(row(self.account, "@sam").is_new)
        self.assertEqual(changes, [{"from": "Mia", "to": "Mia R"}])

    def test_a_partial_read_sets_checked_at(self):
        seed(self.account, [chat("@mia")])
        self.account.refresh_from_db()
        before = self.account.checked_at
        partial(self.account, [chat("@mia")])
        self.account.refresh_from_db()
        self.assertGreater(self.account.checked_at, before)

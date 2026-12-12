from django.test import TestCase

from inbox import services
from inbox.models import Conversation
from inbox.tests.helpers import chat, make_account, seed


def raw(handle, preview="hi"):
    return {"handle": handle, "name": handle.lstrip("@").title(), "preview": preview}


def stored(account):
    return sorted(
        Conversation.objects.filter(account=account).values_list(
            "handle",
            "name",
            "preview",
            "position",
            "streak_days",
            "removed",
            "missed_reads",
            "is_new",
            "rename_of__handle",
        )
    )


class QuickCheckTests(TestCase):
    def setUp(self):
        self.account = make_account()

    def check(self, items, at):
        quick_check = {"from": at}
        services.import_chats(self.account, items, quick_check=quick_check)
        return quick_check["missed"]

    def test_no_streak_chat_below_the_stop_means_zero(self):
        seed(self.account, [chat("@a"), chat("@b", 4), chat("@c"), chat("@d")])
        items = [raw("@a"), raw("@b"), raw("@c"), raw("@d")]
        self.assertEqual(self.check(items, 2), 0)

    def test_a_streak_chat_below_the_stop_is_counted(self):
        seed(self.account, [chat("@a"), chat("@b"), chat("@c", 4), chat("@d", 9)])
        items = [raw("@a"), raw("@b"), raw("@c"), raw("@d")]
        self.assertEqual(self.check(items, 1), 2)

    def test_a_new_chat_below_the_stop_pointing_at_a_streak_chat_is_counted(self):
        seed(self.account, [chat("@a"), chat("@old", 7)])
        # @old came back under a new handle with the same last message
        items = [raw("@a"), raw("@new")]
        self.assertEqual(self.check(items, 1), 1)
        self.assertEqual(
            Conversation.objects.get(handle="@new").rename_of.handle, "@old"
        )

    def test_a_new_chat_pointing_at_a_chat_without_a_streak_is_not_counted(self):
        seed(self.account, [chat("@a"), chat("@old")])
        self.assertEqual(self.check([raw("@a"), raw("@new")], 1), 0)

    def test_chats_above_the_stop_are_never_counted(self):
        seed(self.account, [chat("@a", 3), chat("@b"), chat("@old", 7)])
        # @a is a streak chat, @new points at @old, both above the stop point
        items = [raw("@new"), raw("@a"), raw("@b")]
        self.assertEqual(self.check(items, 2), 0)

    def test_the_stop_point_past_the_end_of_the_list_means_zero(self):
        seed(self.account, [chat("@a", 3), chat("@b")])
        self.assertEqual(self.check([raw("@a"), raw("@b")], 500), 0)

    def test_dropped_non_chats_do_not_shift_the_stop_point(self):
        seed(self.account, [chat("@a", 3), chat("@b"), chat("@c", 5)])
        junk = {"handle": "\U0001f525", "name": "x", "preview": ""}
        self.assertTrue(services.not_a_chat(junk["handle"]))
        items = [junk, raw("@a"), junk, raw("@b"), raw("@c")]
        # raw index 3 is @b, index 1 among the kept chats: only @c is below it
        self.assertEqual(self.check(items, 3), 1)
        # an import clears streaks (the page shows none): store them again
        seed(self.account, [chat("@a", 3), chat("@b"), chat("@c", 5)])
        # raw index 1 is @a: both streak chats are below it
        self.assertEqual(self.check(items, 1), 2)

    def test_the_compare_changes_nothing_that_is_stored(self):
        first = make_account("bo")
        second = make_account("cy")
        for account in (first, second):
            seed(account, [chat("@a"), chat("@b", 5), chat("@old", 7), chat("@gone")])
        items = [raw("@new"), raw("@b"), raw("@a")]
        services.import_chats(first, items)
        quick_check = {"from": 1}
        services.import_chats(second, items, quick_check=quick_check)
        self.assertEqual(quick_check["missed"], 1)
        self.assertEqual(stored(first), stored(second))

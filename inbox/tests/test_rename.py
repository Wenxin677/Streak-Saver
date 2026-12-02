from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from inbox import services
from inbox.adapters.base import Chat
from inbox.models import Conversation
from inbox.tests.helpers import PASSWORD, make_account
from streaks.models import Send

PIC = "https://p16-sign.tiktokcdn.com/tos-avt/abc123~tplv-100x100.jpeg?x-expires=1"
PIC_LATER = (
    "https://p16-sign.tiktokcdn.com/tos-avt/abc123~tplv-200x200.webp?x-expires=9"
)
OTHER_PIC = "https://p16-sign.tiktokcdn.com/tos-avt/zzz999~tplv-100x100.jpeg"


def c(handle, name=None, uid="", preview="hi", avatar=""):
    return Chat(handle, name or handle, preview, avatar=avatar, uid=uid)


class StableIdTests(TestCase):
    def setUp(self):
        self.account = make_account()

    def read(self, *chats):
        services._store(self.account, list(chats))

    def test_a_renamed_chat_is_the_same_row_with_its_streak(self):
        self.read(c("@mia", "Mia", uid="11111"))
        Conversation.objects.update(streak_days=7, streak_manual=True)
        self.read(c("@mia.new", "Mia R", uid="11111"))
        chat = self.account.conversations.get()
        self.assertEqual((chat.handle, chat.name), ("@mia.new", "Mia R"))
        self.assertEqual((chat.streak_days, chat.streak_manual), (7, True))
        self.assertFalse(chat.is_new)

    def test_a_row_stored_before_numbers_gets_its_number_by_handle(self):
        self.read(c("@mia"))
        self.read(c("@mia", uid="11111"))
        self.assertEqual(self.account.conversations.get().tiktok_id, "11111")

    def test_a_read_with_no_number_still_matches_by_handle(self):
        self.read(c("@mia", uid="11111"))
        self.read(c("@mia"))
        chat = self.account.conversations.get()
        self.assertEqual(chat.tiktok_id, "11111")

    def test_a_handle_taken_over_by_another_person_makes_a_new_chat(self):
        self.read(c("@mia", uid="11111"), c("@sam", uid="22222"))
        Conversation.objects.filter(handle="@mia").update(
            streak_days=4, streak_manual=True
        )
        self.read(c("@mia.old", uid="11111"), c("@mia", uid="33333"), c("@sam"))
        mia_old = self.account.conversations.get(tiktok_id="11111")
        self.assertEqual((mia_old.handle, mia_old.streak_days), ("@mia.old", 4))
        self.assertEqual(
            self.account.conversations.get(tiktok_id="33333").handle, "@mia"
        )
        self.assertEqual(self.account.conversations.count(), 3)

    def test_a_person_stored_twice_before_numbers_is_merged(self):
        self.read(c("@mia"), c("@sam"))  # no numbers yet
        old = self.account.conversations.get(handle="@mia")
        old.tiktok_id, old.streak_days, old.streak_manual = "11111", 9, True
        old.save()
        Send.objects.create(conversation=old, day=timezone.localdate(), status="sent")
        twin = self.account.conversations.create(
            handle="@mia.new", name="x", seen_at=timezone.now(), tiktok_id=""
        )
        Send.objects.create(conversation=twin, day=timezone.localdate(), status="sent")
        self.read(c("@mia.new", uid="11111"))
        chat = self.account.conversations.get(tiktok_id="11111")
        self.assertEqual(
            (chat.pk, chat.handle, chat.streak_days), (old.pk, "@mia.new", 9)
        )
        self.assertEqual(chat.sends.count(), 2)
        self.assertFalse(self.account.conversations.filter(pk=twin.pk).exists())

    def test_the_first_read_marks_nothing_new(self):
        self.read(c("@a"), c("@b"), c("@c"))
        self.assertEqual(services.new_chat_count(self.account), 0)

    def test_import_keeps_a_valid_number_and_drops_a_bad_one(self):
        services.import_chats(
            self.account,
            [
                {"handle": "@a", "name": "A", "uid": "12345"},
                {"handle": "@b", "name": "B", "uid": "<script>"},
                {"handle": "@c", "name": "C", "uid": 12345},
            ],
        )
        got = dict(self.account.conversations.values_list("handle", "tiktok_id"))
        self.assertEqual(got, {"@a": "12345", "@b": "", "@c": ""})


class RenameSuggestionTests(TestCase):
    def setUp(self):
        self.account = make_account()

    def read(self, *chats):
        services._store(self.account, list(chats))

    def pairs(self):
        return [
            (o.handle, n.handle) for o, n in services.rename_suggestions(self.account)
        ]

    def test_same_picture_file_suggests_a_rename_even_if_size_changed(self):
        self.read(c("Mia", preview="a", avatar=PIC), c("@sam", preview="b"))
        self.read(c("Mia R", preview="zzz", avatar=PIC_LATER), c("@sam", preview="b"))
        self.assertEqual(self.pairs(), [("Mia", "Mia R")])

    def test_same_last_message_suggests_a_rename(self):
        self.read(c("Mia", preview="see you at 8 tomorrow"), c("@sam", preview="b"))
        self.read(c("Mia R", preview="see you at 8 tomorrow"), c("@sam", preview="b"))
        self.assertEqual(self.pairs(), [("Mia", "Mia R")])

    def test_nothing_suggested_when_two_old_chats_match(self):
        self.read(c("A", preview="x", avatar=PIC), c("B", preview="x", avatar=PIC))
        self.read(c("C", preview="x", avatar=PIC))
        self.assertEqual(self.pairs(), [])

    def test_nothing_suggested_when_two_new_chats_match_one_old(self):
        self.read(c("Mia", preview="x"), c("@sam", preview="s"))
        self.read(c("N1", preview="x"), c("N2", preview="x"), c("@sam", preview="s"))
        self.assertEqual(self.pairs(), [])

    def test_different_numbers_are_different_people(self):
        self.read(c("Mia", uid="11111", avatar=PIC), c("@sam", preview="s"))
        self.read(c("Mia R", uid="22222", avatar=PIC), c("@sam", preview="s"))
        self.assertEqual(self.pairs(), [])

    def test_different_picture_and_message_is_not_suggested(self):
        self.read(c("Mia", preview="a", avatar=PIC), c("@sam", preview="s"))
        self.read(c("Zed", preview="b", avatar=OTHER_PIC), c("@sam", preview="s"))
        self.assertEqual(self.pairs(), [])

    def test_the_first_read_suggests_nothing(self):
        self.read(c("A", preview="x"), c("B", preview="x"))
        self.assertEqual(self.pairs(), [])

    def test_a_suggestion_goes_when_the_old_chat_comes_back(self):
        self.read(c("Mia", preview="x"), c("@sam", preview="s"))
        self.read(c("Mia R", preview="x"), c("@sam", preview="s"))
        self.read(
            c("Mia", preview="x"), c("Mia R", preview="x"), c("@sam", preview="s")
        )
        self.assertEqual(self.pairs(), [])

    def test_confirming_keeps_the_streak_and_history_under_the_new_name(self):
        self.read(c("Mia", preview="x"), c("@sam", preview="s"))
        old = self.account.conversations.get(handle="Mia")
        old.streak_days, old.streak_manual = 12, True
        old.save()
        Send.objects.create(conversation=old, day=timezone.localdate(), status="sent")
        self.read(c("Mia R", preview="x"), c("@sam", preview="s"))
        new = self.account.conversations.get(handle="Mia R")
        kept = services.confirm_rename(self.account, new.pk)
        self.assertEqual((kept.pk, kept.handle, kept.name), (old.pk, "Mia R", "Mia R"))
        self.assertEqual((kept.streak_days, kept.sends.count()), (12, 1))
        self.assertEqual(self.account.conversations.count(), 2)
        self.assertEqual(self.pairs(), [])

    def test_dismissing_is_not_suggested_again_on_the_next_read(self):
        self.read(c("Mia", preview="x"), c("@sam", preview="s"))
        self.read(c("Mia R", preview="x"), c("@sam", preview="s"))
        new = self.account.conversations.get(handle="Mia R")
        self.assertTrue(services.dismiss_rename(self.account, new.pk))
        self.read(c("Mia R", preview="x"), c("@sam", preview="s"))
        self.assertEqual(self.pairs(), [])
        self.assertEqual(self.account.conversations.count(), 3)

    def test_confirm_and_dismiss_ignore_a_chat_with_no_suggestion(self):
        self.read(c("@sam"))
        sam = self.account.conversations.get()
        self.assertIsNone(services.confirm_rename(self.account, sam.pk))
        self.assertFalse(services.dismiss_rename(self.account, sam.pk))


class RenameViewTests(TestCase):
    def setUp(self):
        self.account = make_account()
        services._store(self.account, [c("Mia", preview="x"), c("@sam", preview="s")])
        services._store(self.account, [c("Mia R", preview="x"), c("@sam", preview="s")])
        self.new = self.account.conversations.get(handle="Mia R")
        self.client.login(username="ana", password=PASSWORD)

    def test_the_streaks_page_asks_and_merge_works(self):
        page = self.client.get(reverse("inbox:inbox"))
        self.assertContains(page, "Is Mia R the same chat as Mia?")
        resp = self.client.post(reverse("inbox:confirm_rename", args=[self.new.pk]))
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(Conversation.objects.filter(handle="Mia").exists())
        self.assertTrue(Conversation.objects.filter(handle="Mia R").exists())

    def test_not_the_same_clears_the_question(self):
        self.client.post(reverse("inbox:dismiss_rename", args=[self.new.pk]))
        self.assertNotContains(
            self.client.get(reverse("inbox:inbox")), "the same chat as"
        )
        self.assertEqual(Conversation.objects.count(), 3)

    def test_a_gone_suggestion_goes_back_to_the_list_not_a_404(self):
        url = reverse("inbox:confirm_rename", args=[self.new.pk])
        self.client.post(url)
        self.assertEqual(self.client.post(url).status_code, 302)
        self.assertEqual(
            self.client.post(
                reverse("inbox:dismiss_rename", args=[self.new.pk])
            ).status_code,
            302,
        )

    def test_another_users_suggestion_is_ignored_and_get_is_refused(self):
        make_account("bo")
        self.client.logout()
        self.client.login(username="bo", password=PASSWORD)
        url = reverse("inbox:confirm_rename", args=[self.new.pk])
        self.assertEqual(self.client.post(url).status_code, 302)
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertTrue(Conversation.objects.filter(handle="Mia").exists())


class PictureFirstTests(TestCase):
    def setUp(self):
        self.account = make_account()

    def read(self, *chats):
        services._store(self.account, list(chats))

    def pairs(self):
        return [
            (o.handle, n.handle) for o, n in services.rename_suggestions(self.account)
        ]

    def test_a_shared_picture_wins_over_a_shared_last_message(self):
        self.read(
            c("Mia", preview="a", avatar=PIC),
            c("Zoe", preview="same", avatar=OTHER_PIC),
            c("@sam", preview="s"),
        )
        self.read(c("Mia R", preview="same", avatar=PIC_LATER), c("@sam", preview="s"))
        self.assertEqual(self.pairs(), [("Mia", "Mia R")])

    def test_a_default_picture_used_by_three_chats_is_not_evidence(self):
        self.read(
            c("A", preview="1", avatar=PIC),
            c("B", preview="2", avatar=PIC),
            c("@sam", preview="s"),
        )
        self.read(c("N", preview="3", avatar=PIC), c("@sam", preview="s"))
        self.assertEqual(self.pairs(), [])

    def test_the_last_message_is_used_only_when_no_picture_matches(self):
        self.read(
            c("Mia", preview="x", avatar=PIC),
            c("Zoe", preview="same", avatar=OTHER_PIC),
            c("@sam", preview="s"),
        )
        self.read(
            c("Mia R", preview="same", avatar=PIC_LATER),
            c("Zoe", preview="same", avatar=OTHER_PIC),
            c("@sam", preview="s"),
        )
        # Zoe is still listed, so only Mia is gone; the picture decides.
        self.assertEqual(self.pairs(), [("Mia", "Mia R")])

    def test_the_last_message_alone_still_suggests_when_there_is_no_picture(self):
        self.read(c("Z2", preview="m"), c("@sam", preview="s"))
        self.read(c("Z3", preview="m"), c("@sam", preview="s"))
        self.assertEqual(self.pairs(), [("Z2", "Z3")])

    def test_suggestions_list_the_longest_streak_first(self):
        self.read(c("A", preview="a"), c("B", preview="b"), c("@sam", preview="s"))
        self.account.conversations.filter(handle="A").update(
            streak_days=2, streak_manual=True
        )
        self.account.conversations.filter(handle="B").update(
            streak_days=9, streak_manual=True
        )
        self.read(c("A2", preview="a"), c("B2", preview="b"), c("@sam", preview="s"))
        self.assertEqual(self.pairs(), [("B", "B2"), ("A", "A2")])

    def test_the_reason_says_picture_or_message(self):
        self.read(c("A", preview="a", avatar=PIC), c("B", preview="b"), c("@s"))
        self.read(c("A2", preview="q", avatar=PIC_LATER), c("B2", preview="b"), c("@s"))
        reasons = {
            n.handle: n.rename_reason
            for _, n in services.rename_suggestions(self.account)
        }
        self.assertEqual(reasons, {"A2": "picture", "B2": "message"})

    def test_the_reason_is_message_when_the_shared_picture_is_a_default(self):
        self.read(
            c("A", preview="same", avatar=PIC),
            c("B", preview="b", avatar=PIC),
            c("C", preview="c", avatar=PIC),
            c("@sam", preview="s"),
        )
        self.read(c("A2", preview="same", avatar=PIC), c("@sam", preview="s"))
        reasons = {
            n.handle: n.rename_reason
            for _, n in services.rename_suggestions(self.account)
        }
        self.assertEqual(reasons, {"A2": "message"})

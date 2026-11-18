"""Chats Send now could not find: the reply names them and the chats they may
have become. Nothing is merged without the owner."""

import json

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from inbox import services
from inbox.adapters.base import Chat
from inbox.models import Conversation
from inbox.tests.helpers import make_account
from streaks.models import Send

PIC = "https://p16-sign.tiktokcdn.com/tos-avt/abc123~tplv-100x100.jpeg?x-expires=1"
PIC_LATER = (
    "https://p16-sign.tiktokcdn.com/tos-avt/abc123~tplv-200x200.webp?x-expires=9"
)
OTHER = "https://p16-sign.tiktokcdn.com/tos-avt/zzz999~tplv-100x100.jpeg"


def c(handle, name=None, preview="hi", avatar="", uid=""):
    return Chat(handle, name or handle, preview, avatar=avatar, uid=uid)


class NotFoundTests(TestCase):
    def setUp(self):
        self.account = make_account("ana")
        self.client.force_login(self.account.owner)
        self.url = reverse("inbox:record_sends")

    def read(self, *chats):
        services._store(self.account, list(chats))

    def get(self, handle):
        return self.account.conversations.get(handle=handle)

    def streak(self, handle, days=5):
        self.account.conversations.filter(handle=handle).update(streak_days=days)

    def post(self, **body):
        return self.client.post(
            self.url, json.dumps(body), content_type="application/json"
        )

    def candidates(self, reply, index=0):
        return [x["name"] for x in reply.json()["missing"][index]["candidates"]]

    def seed_gone(self, *chats):
        """Read chats, then give "@mia" a streak; later reads leave it out, as
        when TikTok no longer lists it."""
        self.read(*chats)
        self.account.conversations.filter(handle="@mia").update(
            streak_days=5, streak_manual=True
        )

    def test_missing_handles_get_candidates_by_picture(self):
        self.seed_gone(c("@mia", "Mia", avatar=PIC), c("@sam", avatar=OTHER))
        self.read(
            c("@sam", avatar=OTHER),
            c("@mia2", "Mia R", avatar=PIC_LATER, preview="zzz"),
        )
        reply = self.post(failed=["@mia"], missing=["@mia"])
        mia = self.get("@mia")
        self.assertEqual(
            reply.json()["missing"],
            [
                {
                    "pk": mia.pk,
                    "name": "Mia",
                    "candidates": [{"pk": self.get("@mia2").pk, "name": "Mia R"}],
                }
            ],
        )

    def test_candidates_fall_back_to_last_message_only_without_a_picture_match(self):
        self.seed_gone(c("@mia", "Mia", preview="see you at 8"), c("@sam", "Sam"))
        self.read(
            c("@sam", "Sam", preview="s"),
            c("@new", "New", preview="see you at 8"),
        )
        self.assertEqual(self.candidates(self.post(missing=["@mia"])), ["New"])
        # once a picture matches, the same last message no longer counts
        Conversation.objects.filter(handle="@mia").update(avatar_url=PIC)
        Conversation.objects.filter(handle="@sam").update(avatar_url=PIC)
        self.assertEqual(self.candidates(self.post(missing=["@mia"])), ["Sam"])

    def test_default_picture_is_not_a_candidate(self):
        self.seed_gone(
            c("@mia", preview="a", avatar=PIC),
            c("@b", preview="b", avatar=PIC),
            c("@d", preview="d", avatar=PIC),
        )
        self.assertEqual(self.candidates(self.post(missing=["@mia"])), [])

    def test_a_single_new_candidate_gets_rename_of_and_shows_the_dashboard_card(self):
        self.seed_gone(c("@mia", "Mia", avatar=PIC), c("@sam", preview="s"))
        self.read(
            c("@sam", preview="s"),
            c("@mia2", "Mia R", avatar=PIC_LATER, preview="q"),
        )
        new = self.get("@mia2")
        self.assertTrue(new.is_new)
        self.post(missing=["@mia"])
        new.refresh_from_db()
        self.assertEqual(new.rename_of_id, self.get("@mia").pk)
        page = self.client.get(reverse("home"))
        self.assertEqual(len(page.context["renames"]), 1)
        self.assertContains(page, "Same person?")
        self.assertEqual(self.account.conversations.count(), 3)  # nothing merged
        self.assertEqual(Send.objects.count(), 0)

    def test_a_candidate_claimed_by_two_missing_chats_is_not_suggested(self):
        self.seed_gone(
            c("@mia", avatar=PIC, preview="1"), c("@zoe", avatar=PIC, preview="2")
        )
        Conversation.objects.filter(handle="@zoe").update(
            streak_days=3, streak_manual=True
        )
        self.read(c("@x", avatar=PIC_LATER, preview="3"))
        self.post(missing=["@mia", "@zoe"])
        self.assertIsNone(self.get("@x").rename_of_id)

    def test_a_candidate_that_has_a_streak_is_listed_but_not_suggested(self):
        self.seed_gone(c("@mia", avatar=PIC), c("@x", avatar=PIC_LATER))
        Conversation.objects.filter(handle="@x").update(is_new=True, streak_days=2)
        reply = self.post(missing=["@mia"])
        self.assertEqual(self.candidates(reply), ["@x"])
        self.assertIsNone(self.get("@x").rename_of_id)

    def test_missing_must_be_a_list_of_strings(self):
        for bad in ("@mia", [1], {"a": 1}, None):
            with self.subTest(bad=bad):
                self.assertEqual(self.post(missing=bad).status_code, 400)
        self.assertEqual(Send.objects.count(), 0)

    def test_foreign_and_no_streak_handles_are_ignored(self):
        self.read(c("@mia", preview="x"), c("@sam", preview="x"))
        other = make_account("bo")
        services._store(other, [c("@zed", preview="x")])
        other.conversations.update(streak_days=3)
        self.streak("@mia")
        body = self.post(missing=["@sam", "@zed", "@nobody"]).json()
        self.assertEqual(body["missing"], [])
        body = self.post(missing=["@mia", "@zed"]).json()
        self.assertEqual([m["name"] for m in body["missing"]], ["@mia"])

    def test_the_send_log_and_streak_are_unchanged(self):
        self.read(c("@mia"), c("@sam"))
        self.streak("@mia")
        self.post(failed=["@mia"], missing=["@mia"])
        self.assertEqual(self.get("@mia").streak_days, 5)
        self.assertEqual(
            list(Send.objects.values_list("status", flat=True)), [Send.Status.FAILED]
        )

    def test_different_tiktok_numbers_are_not_candidates(self):
        self.read(
            c("@mia", avatar=PIC, uid="11111"),
            c("@other", avatar=PIC, uid="22222"),
        )
        self.streak("@mia")
        self.assertEqual(self.candidates(self.post(missing=["@mia"])), [])

    def test_at_most_20_chats_and_3_candidates(self):
        self.read(*[c(f"@m{n}", preview=f"p{n}") for n in range(25)])
        Conversation.objects.update(streak_days=2, last_message_at=timezone.now())
        self.assertEqual(
            len(self.post(missing=[f"@m{n}" for n in range(25)]).json()["missing"]), 20
        )
        self.read(
            c("@a", preview="same", avatar=OTHER),
            *[
                c(f"@o{n}", preview="same", avatar=f"https://p.tiktokcdn.com/{n}.jpg")
                for n in range(5)
            ],
        )
        self.streak("@a")
        reply = self.post(missing=["@a"])
        self.assertLessEqual(len(self.candidates(reply)), 3)

    def test_dismiss_then_send_again_does_not_re_suggest(self):
        self.seed_gone(c("@mia", "Mia", avatar=PIC), c("@sam", preview="s"))
        self.read(c("@sam", preview="s"), c("@mia2", "Mia R", avatar=PIC_LATER))
        self.post(missing=["@mia"])
        new = self.get("@mia2")
        self.assertTrue(services.dismiss_rename(self.account, new.pk))
        reply = self.post(missing=["@mia"])
        new.refresh_from_db()
        self.assertIsNone(new.rename_of_id)
        self.assertFalse(new.is_new)
        self.assertEqual(self.candidates(reply), ["Mia R"])

    def test_a_missing_chat_the_last_read_listed_gets_candidates_but_no_rename_of(
        self,
    ):
        self.seed_gone(c("@mia", "Mia", avatar=PIC), c("@sam", preview="s"))
        self.read(
            c("@mia", "Mia", avatar=PIC),
            c("@sam", preview="s"),
            c("@mia2", "Mia R", avatar=PIC_LATER),
        )
        reply = self.post(missing=["@mia"])
        self.assertEqual(self.candidates(reply), ["Mia R"])
        self.assertIsNone(self.get("@mia2").rename_of_id)

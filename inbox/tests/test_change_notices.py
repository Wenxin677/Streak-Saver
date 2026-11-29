"""The stored notices the dashboard shows: a contact's changed name or picture,
and a streak chat a send could not find."""

import json

from django.test import TestCase
from django.urls import reverse

from inbox import services
from inbox.adapters.base import Chat
from inbox.tests.helpers import PASSWORD, make_account
from streaks import services as streak_services

PIC = "https://p16-sign.tiktokcdn.com/tos-avt/abc123~tplv-100x100.jpeg?x-expires=1"
PIC_SIZED = (
    "https://p16-sign.tiktokcdn.com/tos-avt/abc123~tplv-200x200.webp?x-expires=9"
)
PIC_NEW = "https://p16-sign.tiktokcdn.com/tos-avt/zzz999~tplv-100x100.jpeg"


def c(name, handle="@mia", uid="11111", avatar=PIC):
    return Chat(handle, name, "hi", avatar=avatar, uid=uid)


class ChangeNoticeTests(TestCase):
    def setUp(self):
        self.account = make_account("ana")
        self.client.login(username="ana", password=PASSWORD)
        self.read(c("Mia"))

    def read(self, *chats):
        services._store(self.account, list(chats))

    def chat(self):
        return self.account.conversations.get(tiktok_id="11111")

    def test_a_new_name_records_the_old_one(self):
        self.read(c("Mia R", "@mia.r"))
        chat = self.chat()
        self.assertEqual(chat.renamed_from, "Mia")
        self.assertIsNotNone(chat.renamed_at)

    def test_a_second_new_name_keeps_the_original(self):
        self.read(c("Mia R"))
        self.read(c("Mia Rose"))
        self.assertEqual(self.chat().renamed_from, "Mia")

    def test_going_back_to_the_original_name_clears_the_notice(self):
        self.read(c("Mia R"))
        self.read(c("Mia"))
        chat = self.chat()
        self.assertEqual((chat.renamed_from, chat.renamed_at), ("", None))

    def test_a_picture_only_change_has_no_old_name(self):
        self.read(c("Mia", avatar=PIC_NEW))
        chat = self.chat()
        self.assertEqual(chat.renamed_from, "")
        self.assertIsNotNone(chat.renamed_at)
        self.assertEqual(chat.avatar_url, PIC_NEW)

    def test_the_same_picture_at_another_size_is_no_change(self):
        self.read(c("Mia", avatar=PIC_SIZED))
        self.assertIsNone(self.chat().renamed_at)

    def test_a_read_without_a_picture_is_no_change(self):
        self.read(c("Mia", avatar=""))
        self.assertIsNone(self.chat().renamed_at)

    def test_an_unchanged_read_keeps_an_unanswered_notice(self):
        self.read(c("Mia R"))
        at = self.chat().renamed_at
        self.read(c("Mia R"))
        chat = self.chat()
        self.assertEqual((chat.renamed_from, chat.renamed_at), ("Mia", at))

    def test_a_new_chat_has_no_notice(self):
        self.read(c("Mia"), c("Sam", "@sam", uid="22222", avatar=PIC_NEW))
        self.assertFalse(
            self.account.conversations.filter(renamed_at__isnull=False)
            .exclude(tiktok_id="11111")
            .exists()
        )

    def test_dismiss_change_clears_it_and_goes_home(self):
        self.read(c("Mia R"))
        url = reverse("inbox:dismiss_change", args=[self.chat().pk])
        resp = self.client.post(url, {"back": "home"})
        self.assertRedirects(resp, reverse("home"), fetch_redirect_response=False)
        chat = self.chat()
        self.assertEqual((chat.renamed_from, chat.renamed_at), ("", None))

    def test_dismiss_change_refuses_another_accounts_chat(self):
        self.read(c("Mia R"))
        other = make_account("bo")
        self.client.login(username="bo", password=PASSWORD)
        url = reverse("inbox:dismiss_change", args=[self.chat().pk])
        self.assertEqual(self.client.post(url).status_code, 404)
        self.assertIsNotNone(self.chat().renamed_at)
        self.assertIsNotNone(other.pk)

    def test_dismiss_change_needs_post_and_login(self):
        url = reverse("inbox:dismiss_change", args=[self.chat().pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.logout()
        self.assertEqual(self.client.post(url).status_code, 302)


class NotFoundNoticeTests(TestCase):
    def setUp(self):
        self.account = make_account("ana")
        self.client.login(username="ana", password=PASSWORD)
        self.read(c("Mia"), c("Sam", "@sam", uid="22222", avatar=PIC_NEW))
        self.account.conversations.filter(handle="@mia").update(
            streak_days=5, streak_manual=True
        )
        self.url = reverse("inbox:record_sends")

    def read(self, *chats):
        services._store(self.account, list(chats))

    def mia(self):
        return self.account.conversations.get(handle="@mia")

    def post_missing(self, *handles):
        return self.client.post(
            self.url,
            json.dumps({"missing": list(handles)}),
            content_type="application/json",
        )

    def test_the_sends_view_marks_a_streak_chat_not_found(self):
        reply = self.post_missing("@mia")
        self.assertEqual(reply.status_code, 200)
        self.assertEqual([m["name"] for m in reply.json()["missing"]], ["Mia"])
        self.assertIsNotNone(self.mia().not_found_at)

    def test_a_chat_without_a_streak_or_unknown_handle_is_not_marked(self):
        self.post_missing("@sam", "@nobody")
        self.assertFalse(
            self.account.conversations.filter(not_found_at__isnull=False).exists()
        )

    def test_a_later_read_listing_the_chat_clears_it(self):
        self.post_missing("@mia")
        self.read(c("Mia"))
        self.assertIsNone(self.mia().not_found_at)

    def test_a_read_that_leaves_it_out_keeps_the_mark(self):
        self.post_missing("@mia")
        self.read(c("Sam", "@sam", uid="22222", avatar=PIC_NEW))
        self.assertIsNotNone(self.mia().not_found_at)

    def test_a_good_send_clears_it(self):
        self.post_missing("@mia")
        day = streak_services.local_now(
            streak_services.schedule_for(self.account)
        ).date()
        streak_services.record_laptop_sends(self.account, day, ["@mia"], [], [])
        self.assertIsNone(self.mia().not_found_at)

    def test_removing_the_chat_clears_it(self):
        self.post_missing("@mia")
        self.account.conversations.filter(handle="@mia").update(streak_days=0)
        self.assertTrue(services.remove_chat(self.account, self.mia().pk))
        self.assertIsNone(self.mia().not_found_at)

    def test_dismiss_clears_it_and_goes_home(self):
        self.post_missing("@mia")
        url = reverse("inbox:dismiss_not_found", args=[self.mia().pk])
        resp = self.client.post(url, {"back": "home"})
        self.assertRedirects(resp, reverse("home"), fetch_redirect_response=False)
        self.assertIsNone(self.mia().not_found_at)

    def test_dismiss_refuses_another_accounts_chat(self):
        self.post_missing("@mia")
        make_account("bo")
        self.client.login(username="bo", password=PASSWORD)
        url = reverse("inbox:dismiss_not_found", args=[self.mia().pk])
        self.assertEqual(self.client.post(url).status_code, 404)
        self.assertIsNotNone(self.mia().not_found_at)

    def test_dismiss_needs_post_and_login(self):
        url = reverse("inbox:dismiss_not_found", args=[self.mia().pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.logout()
        self.assertEqual(self.client.post(url).status_code, 302)

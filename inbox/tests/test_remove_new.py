"""Removing a chat with no streak, the new-chat alert, and big chat lists."""

import json

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from inbox import services
from inbox.tests.helpers import PASSWORD, make_account


def raw(*handles):
    return [
        {"handle": h, "name": h.lstrip("@").title(), "preview": "hi"} for h in handles
    ]


class NewChatTests(TestCase):
    def setUp(self):
        self.account = make_account(connected=False)

    def test_the_first_read_marks_nothing_new(self):
        services.import_chats(self.account, raw("@a", "@b"))
        self.assertEqual(services.new_chat_count(self.account), 0)

    def test_a_later_read_marks_only_unseen_chats_new(self):
        services.import_chats(self.account, raw("@a", "@b"))
        services.import_chats(self.account, raw("@a", "@b", "@c"))
        new = self.account.conversations.filter(is_new=True)
        self.assertEqual([c.handle for c in new], ["@c"])
        services.import_chats(self.account, raw("@a", "@b", "@c"))
        self.assertEqual(services.new_chat_count(self.account), 1)

    def test_saving_the_picker_clears_new(self):
        services.import_chats(self.account, raw("@a"))
        services.import_chats(self.account, raw("@a", "@c"))
        services.set_streaks(self.account, {"picker": "1"})
        self.assertEqual(services.new_chat_count(self.account), 0)

    def test_import_reply_and_streaks_page_say_how_many_are_new(self):
        self.client.force_login(self.account.owner)
        url = reverse("inbox:import")

        def post(chats):
            return self.client.post(
                url, json.dumps({"chats": chats}), content_type="application/json"
            )

        post(raw("@a"))
        self.assertEqual(post(raw("@a", "@b", "@c")).json()["new"], 2)
        page = self.client.get(reverse("inbox:inbox"))
        self.assertContains(page, "2 new chats")

    def test_a_removed_chat_is_not_counted_new(self):
        services.import_chats(self.account, raw("@a"))
        services.import_chats(self.account, raw("@a", "@c"))
        chat = self.account.conversations.get(handle="@c")
        services.remove_chat(self.account, chat.pk)
        self.assertEqual(services.new_chat_count(self.account), 0)


class RemoveChatTests(TestCase):
    def setUp(self):
        self.account = make_account(connected=False)
        services.import_chats(self.account, raw("@a", "@b"))
        self.a = self.account.conversations.get(handle="@a")
        self.b = self.account.conversations.get(handle="@b")
        self.client.force_login(self.account.owner)

    def url(self, chat):
        return reverse("inbox:remove_chat", args=[chat.pk])

    def test_removes_a_chat_without_a_streak_and_hides_it_everywhere(self):
        response = self.client.post(self.url(self.a))
        self.assertEqual(response.status_code, 200)
        page = self.client.get(reverse("inbox:inbox") + "?tab=all")
        self.assertNotContains(page, 'aria-label="Has a streak: A"')
        self.assertEqual(
            len(self.client.get(reverse("inbox:inbox") + "?tab=all").context["chats"]),
            1,
        )
        self.assertEqual(
            self.client.get(reverse("inbox:inbox") + "?tab=all").context["all_total"], 1
        )

    def test_reading_tiktok_again_does_not_bring_it_back(self):
        self.client.post(self.url(self.a))
        services.import_chats(self.account, raw("@a", "@b", "@c"))
        shown = [
            c.handle
            for c in self.client.get(reverse("inbox:inbox") + "?tab=all").context[
                "chats"
            ]
        ]
        self.assertEqual(shown, ["@b", "@c"])
        self.assertEqual(self.account.conversations.filter(handle="@a").count(), 1)

    def test_refuses_a_chat_with_a_streak(self):
        services.set_streaks(self.account, {"picker": "1", f"streak-{self.a.pk}": "on"})
        response = self.client.post(self.url(self.a))
        self.assertEqual(response.status_code, 400)
        self.a.refresh_from_db()
        self.assertFalse(self.a.removed)

    def test_a_removed_chat_is_not_sent_to(self):
        self.client.post(self.url(self.a))
        self.assertNotIn(self.a, services_pending(self.account))

    def test_other_accounts_chats_are_untouched(self):
        other = make_account("bo", connected=False)
        services.import_chats(other, raw("@z"))
        chat = other.conversations.get()
        self.assertEqual(self.client.post(self.url(chat)).status_code, 404)
        chat.refresh_from_db()
        self.assertFalse(chat.removed)

    def test_needs_login_and_post(self):
        self.client.logout()
        self.assertEqual(self.client.post(self.url(self.a)).status_code, 302)
        self.client.login(username="ana", password=PASSWORD)
        self.assertEqual(self.client.get(self.url(self.a)).status_code, 405)

    def test_the_remove_button_only_shows_for_chats_without_a_streak(self):
        services.set_streaks(self.account, {"picker": "1", f"streak-{self.a.pk}": "on"})
        page = self.client.get(reverse("inbox:inbox") + "?tab=all").content.decode()
        self.assertNotIn(self.url(self.a), page)
        self.assertIn(self.url(self.b), page)


class BigListTests(TestCase):
    def test_imports_hundreds_of_chats(self):
        account = make_account(connected=False)
        handles = [f"@user{i}" for i in range(600)]
        self.assertEqual(services.import_chats(account, raw(*handles)), 600)
        self.assertEqual(account.conversations.count(), 600)


def services_pending(account):
    from django.utils import timezone

    from streaks import services as streak_services

    return streak_services.pending(account, timezone.localdate())


class OrderTests(TestCase):
    def setUp(self):
        self.account = make_account(connected=False)
        self.client.force_login(self.account.owner)

    def test_the_picker_lists_chats_in_tiktoks_order_not_by_name(self):
        services.import_chats(self.account, raw("@zed", "@amy", "@mia"))
        shown = [
            c.handle
            for c in self.client.get(reverse("inbox:inbox") + "?tab=all").context[
                "chats"
            ]
        ]
        self.assertEqual(shown, ["@zed", "@amy", "@mia"])

    def test_a_later_read_updates_the_order(self):
        services.import_chats(self.account, raw("@zed", "@amy"))
        services.import_chats(self.account, raw("@amy", "@mia", "@zed"))
        shown = [
            c.handle
            for c in self.client.get(reverse("inbox:inbox") + "?tab=all").context[
                "chats"
            ]
        ]
        self.assertEqual(shown, ["@amy", "@mia", "@zed"])

    def test_other_tab_follows_the_order_and_streaks_stay_first_on_all(self):
        services.import_chats(self.account, raw("@a", "@b", "@c"))
        c = self.account.conversations.get(handle="@c")
        services.set_streaks(self.account, {"picker": "1", f"streak-{c.pk}": "on"})
        page = self.client.get(reverse("inbox:inbox") + "?tab=all")
        self.assertEqual([x.handle for x in page.context["chats"]], ["@c", "@a", "@b"])


class ScanDetailsTests(TestCase):
    def setUp(self):
        self.account = make_account(connected=False)
        services.import_chats(self.account, raw("@a"))
        self.client.force_login(self.account.owner)

    def test_the_picker_shows_how_the_read_went(self):
        url = (
            reverse("inbox:inbox")
            + "?tab=all&rows=90&chats=78&same_name=2&rounds=14&stop=end"
        )
        page = self.client.get(url)
        self.assertContains(page, "90 rows seen, 78 chats kept")
        self.assertContains(page, "2 with a name already used")
        self.assertContains(page, "TikTok showed no more chats")

    def test_odd_values_are_ignored_not_shown(self):
        url = reverse("inbox:inbox") + "?tab=all&chats=<b>x</b>&rows=1e9&stop=<script>"
        page = self.client.get(url)
        self.assertNotContains(page, "<script>")
        self.assertNotContains(page, "Last read:")


class MarkStreakTests(TestCase):
    def setUp(self):
        self.account = make_account(connected=False)
        services.import_chats(self.account, raw("@a", "@b"))
        self.client.force_login(self.account.owner)

    def post(self, chat, **data):
        return self.client.post(reverse("inbox:mark_streak", args=[chat.pk]), data)

    def test_the_list_offers_a_streak_button_on_every_chat(self):
        # Every chat has a tile with a tick on the All chats tab, and a
        # "Has a streak" button on the No streak tab.
        page = self.client.get(reverse("inbox:inbox"), {"tab": "all"})
        self.assertContains(page, 'class="pick-streak"', count=2)
        page = self.client.get(reverse("inbox:inbox"), {"tab": "other"})
        self.assertContains(page, 'aria-label="Has a streak: ', count=2)

    def test_marking_a_chat_gives_it_a_streak_and_returns_to_the_tab(self):
        chat = self.account.conversations.get(handle="@a")
        reply = self.post(chat, streak="1", tab="all")
        self.assertRedirects(reply, reverse("inbox:inbox") + "?tab=all")
        chat.refresh_from_db()
        self.assertEqual((chat.streak_days, chat.streak_manual), (1, True))

    def test_unmarking_clears_it_and_a_bad_tab_is_ignored(self):
        chat = self.account.conversations.get(handle="@a")
        self.post(chat, streak="1")
        reply = self.post(chat, streak="0", tab="//evil.example")
        self.assertRedirects(reply, reverse("inbox:inbox"))
        chat.refresh_from_db()
        self.assertEqual((chat.streak_days, chat.streak_manual), (0, False))

    def test_marking_keeps_the_days_already_set(self):
        chat = self.account.conversations.get(handle="@a")
        chat.streak_days = 40
        chat.save()
        self.post(chat, streak="1")
        chat.refresh_from_db()
        self.assertEqual(chat.streak_days, 40)

    def test_another_owners_chat_is_not_found_and_get_is_refused(self):
        other = make_account("other", connected=False)
        services.import_chats(other, raw("@z"))
        theirs = other.conversations.get(handle="@z")
        self.assertEqual(self.post(theirs, streak="1").status_code, 404)
        mine = self.account.conversations.get(handle="@a")
        url = reverse("inbox:mark_streak", args=[mine.pk])
        self.assertEqual(self.client.get(url).status_code, 405)


class EditStreakDaysTests(TestCase):
    def setUp(self):
        self.account = make_account(connected=False)
        services.import_chats(self.account, raw("@a"))
        self.chat = self.account.conversations.get(handle="@a")
        self.chat.streak_days = 12
        self.chat.save()
        self.client.force_login(self.account.owner)
        self.url = reverse("inbox:edit_streak_days", args=[self.chat.pk])

    def test_only_chats_with_a_streak_get_an_edit_button(self):
        page = self.client.get(reverse("inbox:inbox"))
        self.assertContains(page, f'action="{self.url}"')
        self.chat.streak_days = 0
        self.chat.save()
        page = self.client.get(reverse("inbox:inbox"), {"tab": "all"})
        self.assertNotContains(page, f'action="{self.url}"')

    def test_a_new_number_replaces_the_old_one(self):
        reply = self.client.post(self.url, {"days": " 120 ", "tab": "all"})
        self.assertRedirects(reply, reverse("inbox:inbox") + "?tab=all")
        self.chat.refresh_from_db()
        self.assertEqual((self.chat.streak_days, self.chat.streak_manual), (120, True))

    def test_bad_numbers_change_nothing(self):
        for bad in ("", "0", "-3", "abc", "12345", "1.5", "\u0661\u0662"):
            self.client.post(self.url, {"days": bad})
            self.chat.refresh_from_db()
            self.assertEqual(self.chat.streak_days, 12, bad)

    def test_another_owners_chat_is_not_found_and_get_is_refused(self):
        other = make_account("other", connected=False)
        services.import_chats(other, raw("@z"))
        theirs = other.conversations.get(handle="@z")
        url = reverse("inbox:edit_streak_days", args=[theirs.pk])
        self.assertEqual(self.client.post(url, {"days": "5"}).status_code, 404)
        self.assertEqual(self.client.get(self.url).status_code, 405)


class NotAChatTests(TestCase):
    def setUp(self):
        self.account = make_account(connected=False)

    def row(self, handle, name=None):
        return {"handle": handle, "name": name or handle, "preview": ""}

    def test_activity_lines_are_not_stored_as_chats(self):
        count = services.import_chats(
            self.account,
            [
                self.row("@a"),
                self.row("You shared a video"),
                self.row("sent a sticker"),
            ],
        )
        self.assertEqual(count, 1)
        self.assertEqual(self.account.conversations.count(), 1)

    def test_lone_emoji_rows_are_hidden_and_not_stored(self):
        old = self.account.conversations.create(
            handle="\U0001f525#2", name="\U0001f525", seen_at=timezone.now()
        )
        count = services.import_chats(
            self.account,
            [self.row("@a"), self.row("\U0001f525"), self.row("\U0001f44d\U0001f44d")],
        )
        self.assertEqual(count, 1)
        old.refresh_from_db()
        self.assertTrue(old.removed)

    def test_a_read_of_only_activity_lines_is_refused(self):
        with self.assertRaises(ValueError):
            services.import_chats(self.account, [self.row("You shared a video")])

    def test_ones_stored_earlier_are_hidden_on_the_next_read(self):
        old = self.account.conversations.create(
            handle="You shared a video",
            name="You shared a video",
            seen_at=timezone.now(),
        )
        services.import_chats(self.account, [self.row("@a")])
        old.refresh_from_db()
        self.assertTrue(old.removed)

    def test_ones_stored_earlier_are_hidden_when_the_page_opens(self):
        old = self.account.conversations.create(
            handle="You shared a video#2",
            name="You shared a video",
            seen_at=timezone.now(),
        )
        real = self.account.conversations.create(
            handle="@a", name="A", seen_at=timezone.now()
        )
        self.client.force_login(self.account.owner)
        page = self.client.get(reverse("inbox:inbox") + "?tab=all")
        self.assertEqual(page.context["all_total"], 1)
        old.refresh_from_db()
        real.refresh_from_db()
        self.assertTrue(old.removed)
        self.assertFalse(real.removed)

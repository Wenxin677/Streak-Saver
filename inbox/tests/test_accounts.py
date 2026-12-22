"""Linking more than one TikTok account: switch, add, remove, and keeping each
account's chats, sends and imports apart."""

import json

from django.contrib.messages import get_messages
from django.test import Client, TestCase
from django.urls import reverse

from inbox import services
from inbox.models import Conversation, TikTokAccount
from inbox.tests.helpers import PASSWORD, chat, make_account, page_text, seed


class AccountTests(TestCase):
    def setUp(self):
        self.first = make_account("ana")
        self.user = self.first.owner
        seed(self.first, [chat("@mia", 5)])
        self.client.login(username="ana", password=PASSWORD)

    def add(self, label="Second"):
        return self.client.post(reverse("inbox:account_add"), {"label": label})

    def second(self):
        return TikTokAccount.objects.get(owner=self.user, label="Second")

    def streak_names(self):
        return page_text(self.client.get(reverse("inbox:inbox")))

    def test_the_first_account_keeps_the_original_browser_folder(self):
        self.assertEqual(self.first.profile, "")

    def test_adding_makes_a_new_empty_selected_account_with_its_own_folder(self):
        self.assertRedirects(
            self.add(),
            reverse("inbox:connection") + "#accounts",
            fetch_redirect_response=False,
        )
        second = self.second()
        self.assertRegex(second.profile, r"^[0-9a-f]{8}$")
        self.assertFalse(second.linked)
        self.assertEqual(second.conversations.count(), 0)
        self.assertNotIn("Mia", self.streak_names())  # now on the new account

    def test_adding_does_not_clear_the_first_accounts_chats(self):
        self.add()
        self.assertEqual(self.first.conversations.count(), 1)

    def test_switching_back_shows_the_first_accounts_chats(self):
        self.add()
        url = reverse("inbox:account_switch", args=[self.first.pk])
        self.client.post(url)
        self.assertIn("Mia", self.streak_names())

    def test_as_shows_another_account_without_switching(self):
        self.add()  # the second account is now the active one
        second = self.second()
        seed(second, [chat("@zed", 3)])
        # Home names a waiting chat only for a signed-in account.
        TikTokAccount.objects.filter(pk=second.pk).update(
            connected_at="2026-12-01T00:00Z"
        )
        for url in (reverse("inbox:inbox"), reverse("home")):
            shown = page_text(self.client.get(url, {"as": self.first.pk}))
            self.assertIn("Mia", shown)
            self.assertNotIn("Zed", shown)
            self.assertEqual(self.client.session[services.SESSION_KEY], second.pk)
            self.assertIn("Zed", page_text(self.client.get(url)))

    def test_as_for_an_account_that_is_not_the_owners_is_ignored(self):
        other = make_account("bob")
        seed(other, [chat("@eve", 9)])
        self.add()
        for raw in (str(other.pk), "abc", "-1", "1" * 30, ""):
            response = self.client.get(reverse("inbox:inbox"), {"as": raw})
            self.assertNotIn("Eve", page_text(response))
            self.assertNotIn("Mia", page_text(response))  # the active (empty) one
        self.assertEqual(self.client.session[services.SESSION_KEY], self.second().pk)

    def test_each_account_gets_its_own_send_settings(self):
        self.add()
        self.client.get(reverse("inbox:connection"))
        self.assertEqual(
            TikTokAccount.objects.get(label="Second").schedule.timezone, "UTC"
        )
        self.assertNotEqual(self.first.pk, self.second().pk)

    def test_names_are_checked(self):
        for bad in ("x" * 61,):
            self.add(bad)
        self.add("Second")
        self.add("second")  # same name, any case
        self.assertEqual(TikTokAccount.objects.filter(owner=self.user).count(), 2)

    def test_there_is_a_limit(self):
        for n in range(services.MAX_ACCOUNTS + 2):
            self.add(f"Acct {n}")
        count = TikTokAccount.objects.filter(owner=self.user).count()
        self.assertEqual(count, services.MAX_ACCOUNTS)

    def test_switching_to_someone_elses_account_is_a_404(self):
        other = make_account("bob")
        url = reverse("inbox:account_switch", args=[other.pk])
        self.assertEqual(self.client.post(url).status_code, 404)

    def test_inline_switch_answers_with_an_event_and_no_reload(self):
        second = services.add_account(self.user, "Second")
        url = reverse("inbox:account_switch", args=[second.pk])
        response = self.client.post(
            url, {"inline": "1"}, headers={"HX-Request": "true"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"")
        self.assertNotIn("HX-Refresh", response)
        event = json.loads(response["HX-Trigger"])
        self.assertEqual(
            event,
            {
                "nyro:account": {
                    "account": second.pk,
                    "profile": second.profile,
                    "linked": second.linked,
                    "label": "Second",
                }
            },
        )
        self.assertEqual(self.client.session[services.SESSION_KEY], second.pk)

    def test_inline_switch_queues_no_message(self):
        second = services.add_account(self.user, "Second")
        response = self.client.post(
            reverse("inbox:account_switch", args=[second.pk]),
            {"inline": "1"},
            headers={"HX-Request": "true"},
        )
        self.assertEqual([str(m) for m in get_messages(response.wsgi_request)], [])

    def test_plain_switch_is_unchanged(self):
        second = services.add_account(self.user, "Second")
        url = reverse("inbox:account_switch", args=[second.pk])
        # inline without htmx is a plain switch: redirect and a message.
        response = self.client.post(url, {"inline": "1"})
        self.assertEqual(response.status_code, 302)
        self.assertNotIn("HX-Trigger", response)
        self.assertEqual(
            [str(m) for m in get_messages(response.wsgi_request)],
            ["Now using Second."],
        )
        # htmx without inline still reloads.
        response = self.client.post(url, headers={"HX-Request": "true"})
        self.assertEqual(response["HX-Refresh"], "true")
        self.assertNotIn("HX-Trigger", response)

    def test_inline_switch_to_another_users_account_is_404(self):
        other = make_account("bob")
        response = self.client.post(
            reverse("inbox:account_switch", args=[other.pk]),
            {"inline": "1"},
            headers={"HX-Request": "true"},
        )
        self.assertEqual(response.status_code, 404)
        self.assertNotEqual(self.client.session.get(services.SESSION_KEY), other.pk)

    def test_the_streaks_page_carries_the_accounts(self):
        services.add_account(self.user, "Second")
        response = self.client.get(reverse("inbox:inbox"))
        self.assertEqual(len(response.context["accounts"]), 2)
        self.assertEqual(response.context["max_accounts"], services.MAX_ACCOUNTS)

    def test_switch_from_the_card_asks_htmx_to_reload(self):
        second = services.add_account(self.user, "Second")
        url = reverse("inbox:account_switch", args=[second.pk])
        response = self.client.post(url, headers={"HX-Request": "true"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["HX-Refresh"], "true")
        # The answer is the new account's card, so the reloaded page needs no fetch.
        self.assertContains(response, 'data-card-account="%d"' % second.pk)
        self.assertEqual(self.client.session[services.SESSION_KEY], second.pk)
        self.assertEqual(
            [str(m) for m in get_messages(response.wsgi_request)],
            ["Now using Second."],
        )

    def test_switch_without_htmx_still_goes_to_settings(self):
        second = services.add_account(self.user, "Second")
        url = reverse("inbox:account_switch", args=[second.pk])
        response = self.client.post(url)
        self.assertRedirects(
            response,
            reverse("inbox:connection") + "#accounts",
            fetch_redirect_response=False,
        )
        self.assertNotIn("HX-Refresh", response)

    def test_switch_to_another_users_account_is_404_from_htmx_too(self):
        other = make_account("bob")
        url = reverse("inbox:account_switch", args=[other.pk])
        response = self.client.post(url, headers={"HX-Request": "true"})
        self.assertEqual(response.status_code, 404)
        self.assertNotIn("HX-Refresh", response)

    def test_switch_needs_post(self):
        url = reverse("inbox:account_switch", args=[self.first.pk])
        self.assertEqual(
            self.client.get(url, headers={"HX-Request": "true"}).status_code, 405
        )

    def test_switch_needs_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.login(username="ana", password=PASSWORD)
        url = reverse("inbox:account_switch", args=[self.first.pk])
        response = client.post(url, headers={"HX-Request": "true"})
        self.assertEqual(response.status_code, 403)

    def test_removing_someone_elses_account_is_a_404_and_changes_nothing(self):
        self.add()
        other = make_account("bob")
        url = reverse("inbox:account_remove", args=[other.pk])
        self.assertEqual(self.client.post(url).status_code, 404)
        self.assertTrue(TikTokAccount.objects.filter(pk=other.pk).exists())

    def test_the_last_account_cannot_be_removed(self):
        url = reverse("inbox:account_remove", args=[self.first.pk])
        self.client.post(url)
        self.assertTrue(TikTokAccount.objects.filter(pk=self.first.pk).exists())

    def test_removing_deletes_that_accounts_chats_only(self):
        self.add()
        second = self.second()
        self.client.post(reverse("inbox:account_remove", args=[second.pk]))
        self.assertFalse(TikTokAccount.objects.filter(pk=second.pk).exists())
        self.assertEqual(Conversation.objects.filter(account=self.first).count(), 1)
        self.assertIn("Mia", self.streak_names())  # falls back to the first

    def test_the_account_actions_are_post_only_and_need_login(self):
        urls = [
            reverse("inbox:account_add"),
            reverse("inbox:account_switch", args=[self.first.pk]),
            reverse("inbox:account_remove", args=[self.first.pk]),
        ]
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 405)
        self.client.logout()
        for url in urls:
            self.assertEqual(self.client.post(url).status_code, 302)
        self.assertEqual(TikTokAccount.objects.filter(owner=self.user).count(), 1)

    def test_settings_lists_the_accounts_and_the_active_one(self):
        self.add()
        body = self.client.get(reverse("inbox:connection")).content.decode()
        self.assertIn("Second (In use)", body)
        self.assertIn("Use this account", body)
        self.assertIn(f'data-profile="{self.second().profile}"', body)

    def test_the_page_names_the_account_only_when_there_are_several(self):
        self.assertNotIn("<b>Main</b>", self.streak_names())
        self.add()
        self.client.post(reverse("inbox:account_switch", args=[self.first.pk]))
        self.assertIn("<b>Main</b>", self.streak_names())


class ImportTargetTests(TestCase):
    """A chat list or send log lands on the account the page was drawn for, even
    if another tab switched accounts meanwhile."""

    def setUp(self):
        self.first = make_account("ana")
        self.user = self.first.owner
        self.second = services.add_account(self.user, "Second")
        self.client.login(username="ana", password=PASSWORD)
        # This browser session is on the second account.
        self.client.post(reverse("inbox:account_switch", args=[self.second.pk]))

    def post(self, name, payload):
        return self.client.post(
            reverse(name), json.dumps(payload), content_type="application/json"
        )

    def test_an_import_goes_to_the_account_named_in_it(self):
        chats = [{"handle": "@mia", "name": "Mia", "preview": "hi"}]
        response = self.post("inbox:import", {"account": self.first.pk, "chats": chats})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.first.conversations.count(), 1)
        self.assertEqual(self.second.conversations.count(), 0)

    def test_without_an_account_it_goes_to_the_active_one(self):
        chats = [{"handle": "@mia", "name": "Mia", "preview": "hi"}]
        self.post("inbox:import", {"chats": chats})
        self.assertEqual(self.second.conversations.count(), 1)
        self.assertEqual(self.first.conversations.count(), 0)

    def test_someone_elses_account_id_is_ignored(self):
        other = make_account("bob")
        chats = [{"handle": "@mia", "name": "Mia", "preview": "hi"}]
        self.post("inbox:import", {"account": other.pk, "chats": chats})
        self.assertEqual(other.conversations.count(), 0)
        self.assertEqual(self.second.conversations.count(), 1)

    def test_a_bool_is_not_an_account_id(self):
        chats = [{"handle": "@mia", "name": "Mia", "preview": "hi"}]
        self.post("inbox:import", {"account": True, "chats": chats})
        self.assertEqual(self.second.conversations.count(), 1)

    def test_the_send_log_goes_to_the_account_named_in_it(self):
        seed(self.first, [chat("@mia", 5)])
        response = self.post(
            "inbox:record_sends",
            {"account": self.first.pk, "sent": ["@mia"], "emoji": [], "failed": []},
        )
        self.assertEqual(
            response.json(), {"count": 1, "failed_names": [], "missing": []}
        )


class BlankLabelTests(TestCase):
    def setUp(self):
        self.user = make_account("ana").owner

    def test_a_blank_label_becomes_account_n(self):
        self.assertEqual(services.add_account(self.user, "  ").label, "Account 2")

    def test_account_n_skips_names_in_use(self):
        services.add_account(self.user, "account 2")
        self.assertEqual(services.add_account(self.user, "").label, "Account 3")

import json
from unittest import mock

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from inbox import services
from inbox.models import Conversation
from inbox.tests.helpers import PASSWORD, chat, make_account, seed

CHATS = [
    {"handle": "@mia", "name": "Mia", "preview": "hi"},
    {"handle": "@sam", "name": "Sam", "preview": ""},
]


class ImportChatsTests(TestCase):
    def setUp(self):
        self.account = make_account(connected=False)

    def test_stores_chats_without_streaks_and_links_the_account(self):
        self.assertFalse(self.account.linked)
        self.assertEqual(services.import_chats(self.account, CHATS), 2)
        self.account.refresh_from_db()
        self.assertTrue(self.account.linked)
        self.assertEqual(
            list(self.account.conversations.values_list("streak_days", flat=True)),
            [0, 0],
        )

    def test_a_picked_streak_survives_reading_the_chats_again(self):
        services.import_chats(self.account, CHATS)
        Conversation.objects.filter(handle="@mia").update(
            streak_days=5, streak_manual=True
        )
        services.import_chats(self.account, CHATS[:1])
        self.assertEqual(Conversation.objects.get(handle="@mia").streak_days, 5)

    def test_bad_lists_are_refused(self):
        too_many = [
            {"handle": f"@u{i}", "name": "x"} for i in range(services.MAX_IMPORT + 1)
        ]
        for bad in (None, [], "x", {"a": 1}, [1], [{"name": "x"}], too_many):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                services.import_chats(self.account, bad)
        bad_types = [{"handle": "@a", "name": 5}, {"handle": " ", "name": "x"}]
        for item in bad_types:
            with self.subTest(item=item), self.assertRaises(ValueError):
                services.import_chats(self.account, [item])
        self.assertEqual(self.account.conversations.count(), 0)

    def fill(self, account, count):
        Conversation.objects.bulk_create(
            Conversation(
                account=account, handle=f"@f{i}", name="x", seen_at=timezone.now()
            )
            for i in range(count)
        )

    def test_an_import_past_the_account_cap_is_refused_and_stores_nothing(self):
        with mock.patch.object(services, "MAX_CHATS_PER_ACCOUNT", 5):
            self.fill(self.account, 4)
            with self.assertRaises(ValueError):
                services.import_chats(self.account, CHATS)
        self.assertEqual(self.account.conversations.count(), 4)
        self.assertFalse(self.account.conversations.filter(handle="@mia").exists())

    def test_an_import_up_to_the_cap_works_and_known_chats_do_not_count_new(self):
        with mock.patch.object(services, "MAX_CHATS_PER_ACCOUNT", 5):
            self.fill(self.account, 3)
            self.assertEqual(services.import_chats(self.account, CHATS), 2)
            self.assertEqual(services.import_chats(self.account, CHATS), 2)
        self.assertEqual(self.account.conversations.count(), 5)

    def test_hidden_chats_do_not_count_toward_the_cap(self):
        with mock.patch.object(services, "MAX_CHATS_PER_ACCOUNT", 5):
            self.fill(self.account, 5)
            self.account.conversations.update(removed=True)
            self.assertEqual(services.import_chats(self.account, CHATS), 2)

    def test_another_accounts_chats_are_not_counted_toward_the_cap(self):
        other = make_account("bo", connected=False)
        with mock.patch.object(services, "MAX_CHATS_PER_ACCOUNT", 5):
            self.fill(other, 5)
            self.assertEqual(services.import_chats(self.account, CHATS), 2)

    def test_long_fields_are_cut(self):
        long = {"handle": "@" + "a" * 500, "name": "n" * 500, "preview": "p" * 500}
        services.import_chats(self.account, [long])
        chat = self.account.conversations.get()
        self.assertEqual(
            (len(chat.handle), len(chat.name), len(chat.preview)), (200, 200, 300)
        )


class AvatarTests(TestCase):
    GOOD = "https://p16-sign.tiktokcdn.com/obj/a.jpeg?x=1"

    def setUp(self):
        self.account = make_account(connected=False)

    def test_a_tiktok_picture_link_is_stored(self):
        item = {"handle": "@mia", "name": "Mia", "avatar": self.GOOD}
        services.import_chats(self.account, [item])
        self.assertEqual(self.account.conversations.get().avatar_url, self.GOOD)

    def test_other_links_are_dropped(self):
        bad = [
            "http://p16.tiktokcdn.com/a.jpeg",
            "https://evil.example/a.jpeg",
            "https://tiktokcdn.com.evil.example/a.jpeg",
            "https://eviltiktokcdn.com/a.jpeg",
            "https://user@p16.tiktokcdn.com/a.jpeg",
            "https://p16.tiktokcdn.com:8443/a.jpeg",
            "javascript:alert(1)",
            "data:image/png;base64,AAAA",
            "https://p16.tiktokcdn.com/" + "a" * 1000,
            "https://[bad",
            5,
            None,
            "",
        ]
        for value in bad:
            with self.subTest(value=value):
                self.assertEqual(services.clean_avatar(value), "")
        item = {"handle": "@mia", "name": "Mia", "avatar": bad[1]}
        services.import_chats(self.account, [item])
        self.assertEqual(self.account.conversations.get().avatar_url, "")

    def test_a_scan_without_a_picture_keeps_the_old_one(self):
        item = {"handle": "@mia", "name": "Mia", "avatar": self.GOOD}
        services.import_chats(self.account, [item])
        services.import_chats(self.account, [{"handle": "@mia", "name": "Mia"}])
        self.assertEqual(self.account.conversations.get().avatar_url, self.GOOD)

    def test_the_page_shows_the_picture_and_keeps_the_letter(self):
        item = {"handle": "@mia", "name": "Mia", "avatar": self.GOOD}
        services.import_chats(self.account, [item])
        Conversation.objects.update(streak_days=3)
        self.client.login(username="ana", password=PASSWORD)
        body = self.client.get(reverse("inbox:inbox")).content.decode()
        self.assertIn(f'src="{self.GOOD.replace("&", "&amp;")}"', body)
        self.assertIn('referrerpolicy="no-referrer"', body)
        csp = self.client.get(reverse("inbox:inbox"))["Content-Security-Policy"]
        self.assertIn("https://*.tiktokcdn.com", csp)
        self.assertNotIn("https://*;", csp)


class ImportViewTests(TestCase):
    def setUp(self):
        self.account = make_account(connected=False)
        self.url = reverse("inbox:import")

    def post(self, payload, **extra):
        return self.client.post(
            self.url, json.dumps(payload), content_type="application/json", **extra
        )

    def test_needs_login_and_post(self):
        self.assertEqual(self.post({"chats": CHATS}).status_code, 302)
        self.client.login(username="ana", password=PASSWORD)
        self.assertEqual(self.client.get(self.url).status_code, 405)

    def test_imports_and_points_at_the_picker(self):
        self.client.login(username="ana", password=PASSWORD)
        response = self.post({"chats": CHATS})
        self.assertEqual(
            response.json(),
            {
                "count": 2,
                "new": 0,
                "next": reverse("inbox:edit"),
                "renames": 0,
                "changed": [],
            },
        )

    def test_refuses_bad_input_without_saving(self):
        self.client.login(username="ana", password=PASSWORD)
        self.assertEqual(self.post({"chats": []}).status_code, 400)
        self.assertEqual(self.post([1]).status_code, 400)
        bad = self.client.post(self.url, "not json", content_type="application/json")
        self.assertEqual(bad.status_code, 400)
        huge = self.post({"chats": CHATS}, CONTENT_LENGTH="999999999")
        self.assertEqual(huge.status_code, 413)
        self.assertEqual(self.account.conversations.count(), 0)

    def test_unstorable_text_is_refused_without_codec_details(self):
        self.client.login(username="ana", password=PASSWORD)
        avatar = "https://p16.tiktokcdn.com/\ud800"
        response = self.post({"chats": [CHATS[0] | {"avatar": avatar}]})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"error": "Bad request."})
        self.assertEqual(self.account.conversations.count(), 0)

    def test_needs_the_csrf_token(self):
        from django.test import Client

        client = Client(enforce_csrf_checks=True)
        client.login(username="ana", password=PASSWORD)
        response = client.post(
            self.url, json.dumps({"chats": CHATS}), content_type="application/json"
        )
        self.assertEqual(response.status_code, 403)

    def test_partial_true_is_passed_to_the_import(self):
        self.client.login(username="ana", password=PASSWORD)
        self.post({"chats": CHATS})
        with mock.patch.object(
            services, "import_chats", wraps=services.import_chats
        ) as spy:
            self.post({"chats": CHATS[:1], "partial": True})
        self.assertIs(spy.call_args.kwargs["partial"], True)
        self.assertFalse(self.account.conversations.get(handle="@sam").removed)

    def test_partial_missing_or_false_is_a_full_read(self):
        self.client.login(username="ana", password=PASSWORD)
        self.post({"chats": CHATS})
        self.post({"chats": CHATS[:1]})
        self.assertTrue(self.account.conversations.get(handle="@sam").removed)
        self.post({"chats": CHATS})
        self.post({"chats": CHATS[:1], "partial": False})
        self.assertTrue(self.account.conversations.get(handle="@sam").removed)

    def test_a_partial_that_is_not_a_boolean_is_refused_and_saves_nothing(self):
        self.client.login(username="ana", password=PASSWORD)
        for bad in (1, "true", None):
            response = self.post({"chats": CHATS, "partial": bad})
            self.assertEqual(response.status_code, 400, bad)
            self.assertEqual(
                response.json(), {"error": "partial must be true or false."}
            )
        self.assertEqual(self.account.conversations.count(), 0)

    def seed_streak_below(self):
        seed(self.account, [chat("@sam"), chat("@mia", 4)])

    def test_compare_at_returns_quick_miss(self):
        self.client.login(username="ana", password=PASSWORD)
        self.seed_streak_below()
        chats = [CHATS[1], CHATS[0]]
        reply = self.post({"chats": chats, "compare_at": 1}).json()
        self.assertEqual(reply["quick_miss"], 1)
        self.assertEqual(reply["count"], 2)
        self.assertEqual(
            set(reply), {"count", "new", "next", "renames", "changed", "quick_miss"}
        )
        self.assertEqual(
            self.post({"chats": chats, "compare_at": 2}).json()["quick_miss"], 0
        )
        self.assertNotIn("quick_miss", self.post({"chats": chats}).json())

    def test_compare_at_is_ignored_on_a_partial_read(self):
        self.client.login(username="ana", password=PASSWORD)
        self.seed_streak_below()
        response = self.post(
            {"chats": [CHATS[1], CHATS[0]], "compare_at": 1, "partial": True}
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("quick_miss", response.json())

    def test_a_bad_compare_at_is_ignored_and_the_chats_are_saved(self):
        self.client.login(username="ana", password=PASSWORD)
        self.seed_streak_below()
        too_big = services.MAX_IMPORT + 1
        for bad in ("1", 1.5, True, -1, too_big, None, [1], {"a": 1}):
            with self.subTest(bad=bad):
                response = self.post({"chats": CHATS, "compare_at": bad})
                self.assertEqual(response.status_code, 200)
                self.assertNotIn("quick_miss", response.json())
                self.assertEqual(response.json()["count"], 2)
        self.assertEqual(self.account.conversations.count(), 2)

    def test_another_users_account_is_untouched(self):
        other = make_account("bo", connected=False)
        self.client.login(username="ana", password=PASSWORD)
        self.post({"chats": CHATS})
        self.assertEqual(other.conversations.count(), 0)


class PickerTests(TestCase):
    def setUp(self):
        self.account = make_account(connected=False)
        services.import_chats(self.account, CHATS)
        self.mia = self.account.conversations.get(handle="@mia")
        self.sam = self.account.conversations.get(handle="@sam")
        self.client.force_login(self.account.owner)

    def test_page_offers_a_tick_per_chat(self):
        page = self.client.get(reverse("inbox:inbox") + "?tab=all")
        self.assertContains(page, f'name="streak-{self.mia.pk}"')
        self.assertContains(page, 'name="picker"')

    def test_ticked_chats_get_a_streak_unticked_do_not(self):
        self.client.post(
            reverse("inbox:edit"),
            {"picker": "1", f"streak-{self.mia.pk}": "on", f"days-{self.mia.pk}": ""},
        )
        mia = Conversation.objects.get(pk=self.mia.pk)
        self.assertEqual((mia.streak_days, mia.streak_manual), (1, True))
        self.assertEqual(Conversation.objects.get(pk=self.sam.pk).streak_days, 0)

    def test_typed_days_are_kept_and_unticking_clears_even_with_days_left(self):
        url = reverse("inbox:edit")
        self.client.post(
            url,
            {"picker": "1", f"streak-{self.mia.pk}": "on", f"days-{self.mia.pk}": "40"},
        )
        self.assertEqual(Conversation.objects.get(pk=self.mia.pk).streak_days, 40)
        self.client.post(url, {"picker": "1", f"days-{self.mia.pk}": "40"})
        self.assertEqual(Conversation.objects.get(pk=self.mia.pk).streak_days, 0)

    def test_ticking_again_without_days_keeps_the_old_count(self):
        url = reverse("inbox:edit")
        self.client.post(
            url,
            {"picker": "1", f"streak-{self.mia.pk}": "on", f"days-{self.mia.pk}": "40"},
        )
        self.client.post(url, {"picker": "1", f"streak-{self.mia.pk}": "on"})
        self.assertEqual(Conversation.objects.get(pk=self.mia.pk).streak_days, 40)

    def test_a_bad_number_still_saves_nothing(self):
        self.client.post(
            reverse("inbox:edit"),
            {
                "picker": "1",
                f"streak-{self.mia.pk}": "on",
                f"days-{self.mia.pk}": "abc",
            },
        )
        self.assertEqual(Conversation.objects.get(pk=self.mia.pk).streak_days, 0)


class RecordLaptopSendsTests(TestCase):
    def setUp(self):
        from streaks.models import Send

        self.Send = Send
        self.account = make_account(connected=False)
        services.import_chats(self.account, CHATS)
        Conversation.objects.update(streak_days=4, streak_manual=True)
        self.client.force_login(self.account.owner)
        self.url = reverse("inbox:record_sends")

    def post(self, payload):
        return self.client.post(
            self.url, json.dumps(payload), content_type="application/json"
        )

    def test_a_log_posted_again_is_saved_once(self):
        payload = {"sent": ["@mia"], "failed": ["@sam"], "run": "abc-1"}
        first = self.post(payload).json()
        again = self.post(payload).json()
        self.assertEqual(again, first)
        self.assertEqual(self.Send.objects.count(), 2)

    def test_another_run_or_no_run_id_is_saved_again(self):
        for run in ("abc-1", "abc-2", None, None):
            payload = {"failed": ["@sam"]} | ({"run": run} if run else {})
            self.assertEqual(self.post(payload).json()["count"], 1)
        self.assertEqual(self.Send.objects.count(), 4)

    def test_a_log_that_failed_to_save_can_be_posted_again(self):
        payload = {"sent": ["@mia"], "run": "abc-1"}
        with (
            mock.patch(
                "streaks.services.Send.objects.create", side_effect=RuntimeError
            ),
            self.assertRaises(RuntimeError),
        ):
            self.post(payload)
        self.assertEqual(self.post(payload).json()["count"], 1)
        self.assertEqual(self.Send.objects.count(), 1)

    def test_a_bad_run_id_is_refused(self):
        for run in (5, "a b", "x" * 65, ["a"]):
            with self.subTest(run=run):
                response = self.post({"sent": ["@mia"], "run": run})
                self.assertEqual(response.status_code, 400)
        self.assertEqual(self.Send.objects.count(), 0)

    def test_logs_each_result_and_it_shows_as_sent_today(self):
        response = self.post({"sent": ["@mia"], "emoji": ["@sam"], "failed": []})
        self.assertEqual(
            response.json(), {"count": 2, "failed_names": [], "missing": []}
        )
        statuses = dict(self.Send.objects.values_list("conversation__handle", "status"))
        self.assertEqual(statuses, {"@mia": "sent", "@sam": "sent_emoji"})
        page = self.client.get(reverse("inbox:inbox")).content.decode()
        self.assertEqual(page.count("Sent today"), 2)

    def test_the_settings_page_still_lists_a_chat_already_sent_to_today(self):
        self.post({"sent": ["@mia"], "emoji": [], "failed": []})
        body = self.client.get(reverse("inbox:connection")).content.decode()
        self.assertIn('id="send-handles"', body)
        self.assertIn("@sam", body)
        self.assertIn("@mia", body)

    def test_other_handles_and_bad_input_are_ignored_or_refused(self):
        other = make_account("bo", connected=False)
        services.import_chats(other, [{"handle": "@zed", "name": "Zed"}])
        self.assertEqual(
            self.post({"sent": ["@zed", "@nobody"], "failed": ["@zed"]}).json(),
            {"count": 0, "failed_names": [], "missing": []},
        )
        for bad in ({"sent": "x"}, {"sent": [1]}, [1], {"emoji": [None]}):
            with self.subTest(bad=bad):
                self.assertEqual(self.post(bad).status_code, 400)
        self.assertEqual(self.Send.objects.count(), 0)

    def test_the_chats_not_sent_come_back_by_name(self):
        response = self.post({"sent": ["@sam"], "failed": ["@mia", "@nobody"]})
        self.assertEqual(
            response.json(), {"count": 2, "failed_names": ["Mia"], "missing": []}
        )

    def test_a_failure_part_way_saves_nothing(self):
        with mock.patch.object(
            services, "not_found_candidates", side_effect=RuntimeError
        ):
            with self.assertRaises(RuntimeError):
                self.post({"sent": ["@mia"]})
        self.assertEqual(self.Send.objects.count(), 0)
        self.assertEqual(Conversation.objects.get(handle="@mia").streak_days, 4)

    def test_needs_login_and_post(self):
        self.client.logout()
        self.assertEqual(self.post({"sent": []}).status_code, 302)
        self.client.force_login(self.account.owner)
        self.assertEqual(self.client.get(self.url).status_code, 405)


class ReadReplyTests(TestCase):
    """What the import reply says about renames, and the label sync."""

    def setUp(self):
        self.account = make_account("ana", connected=False)
        self.client.force_login(self.account.owner)
        self.url = reverse("inbox:import")

    def post(self, chats, **extra):
        return self.client.post(
            self.url,
            json.dumps({"chats": chats, **extra}),
            content_type="application/json",
        )

    def label(self):
        self.account.refresh_from_db()
        return self.account.label

    def test_a_renamed_display_name_on_a_known_handle_is_reported_in_changed(self):
        self.post([{"handle": "@mia", "name": "Mia"}])
        reply = self.post([{"handle": "@mia", "name": "Mia R"}]).json()
        self.assertEqual(reply["changed"], [{"from": "Mia", "to": "Mia R"}])
        self.assertEqual(reply["renames"], 0)

    def test_changed_is_capped_at_20(self):
        names = [{"handle": f"@c{n}", "name": f"A{n}"} for n in range(30)]
        self.post(names)
        again = [{"handle": f"@c{n}", "name": f"B{n}"} for n in range(30)]
        self.assertEqual(len(self.post(again).json()["changed"]), 20)

    def test_the_reply_counts_open_rename_suggestions(self):
        self.post([{"handle": "Mia", "name": "Mia", "preview": "see you at 8"}])
        reply = self.post(
            [{"handle": "Mia R", "name": "Mia R", "preview": "see you at 8"}]
        ).json()
        self.assertEqual(reply["renames"], 1)

    def test_me_sets_the_label_to_the_at_name(self):
        self.post(CHATS, me="ana_tt")
        self.assertEqual(self.label(), "@ana_tt")

    def test_me_is_synced_again_when_it_changes(self):
        self.post(CHATS, me="@first.one")
        self.post(CHATS, me="second_one")
        self.assertEqual(self.label(), "@second_one")

    def test_an_invalid_me_leaves_the_label(self):
        for bad in (None, 5, "a", "x" * 25, "@bad name", "<script>", ["x"], ""):
            with self.subTest(me=bad):
                self.post(CHATS, me=bad)
                self.assertEqual(self.label(), "Main")

    def test_me_equal_to_a_chat_handle_is_ignored(self):
        self.post(CHATS, me="mia")
        self.assertEqual(self.label(), "Main")

    def test_me_taken_by_another_account_is_ignored(self):
        other = services.add_account(self.account.owner, "@Taken")
        self.post(CHATS, me="taken")
        self.assertEqual(self.label(), "Main")
        self.assertEqual(other.label, "@Taken")

    def test_a_failed_import_does_not_touch_the_label(self):
        response = self.post([], me="ana_tt")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.label(), "Main")

    def test_me_for_another_owners_account_cannot_be_set(self):
        other = make_account("bo", connected=False)
        self.post(CHATS, me="ana_tt", account=other.pk)
        other.refresh_from_db()
        self.assertEqual(other.label, "Main")
        self.assertEqual(self.label(), "@ana_tt")


class NulCharacterTests(TestCase):
    """PostgreSQL refuses NUL in text, so none may reach a query."""

    def setUp(self):
        self.account = make_account("nia")
        self.client.force_login(self.account.owner)

    def test_nul_is_dropped_from_imported_text_and_avatar_links(self):
        bad = {
            "handle": "@m\0ia",
            "name": "Mi\0a",
            "preview": "h\0i",
            "avatar": "https://p16.tiktokcdn.com/a\0.jpg",
        }
        services.import_chats(self.account, [bad])
        chat = self.account.conversations.get()
        self.assertEqual(
            (chat.handle, chat.name, chat.preview, chat.avatar_url),
            ("@mia", "Mia", "hi", ""),
        )

    def test_a_sends_report_with_nul_is_refused(self):
        reply = self.client.post(
            "/inbox/sends/", {"sent": ["@m\0ia"]}, content_type="application/json"
        )
        self.assertEqual(reply.status_code, 400)

    def test_an_account_name_loses_nul(self):
        self.assertEqual(
            services.add_account(self.account.owner, "Sh\0op").label, "Shop"
        )

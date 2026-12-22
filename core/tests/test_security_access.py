"""Security regression tests: who may reach which route, and hostile input.

ROUTES lists every address outside the admin. test_every_route_is_classified
fails when a route is added without being listed here (and so without a
decision about who may use it).
"""

import io
import json
import zipfile
from html.parser import HTMLParser

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import URLPattern, get_resolver, resolve, reverse
from django.utils import timezone
from django.utils.html import escape

from inbox.models import Conversation, TikTokAccount
from inbox.tests.helpers import PASSWORD, chat, make_account, make_user, seed
from streaks.models import Schedule, Send
from streaks.services import schedule_for

# route: (URL name, access, the method the route is for)
# access: "public" by design, or "login".
ROUTES = {
    "": ("home", "login", "get"),
    "manifest.json": ("manifest", "public", "get"),
    "sw.js": ("service_worker", "public", "get"),
    "offline/": ("offline", "public", "get"),
    "login/": ("login", "public", "get"),
    "logout/": ("logout", "public", "post"),
    "signup/": ("accounts:signup", "public", "get"),
    "inbox/": ("inbox:inbox", "login", "get"),
    "inbox/tiktok/": ("inbox:connection", "login", "get"),
    "inbox/accounts/add/": ("inbox:account_add", "login", "post"),
    "inbox/accounts/<int:pk>/switch/": ("inbox:account_switch", "login", "post"),
    "inbox/accounts/<int:pk>/remove/": ("inbox:account_remove", "login", "post"),
    "inbox/laptop/setup/<str:system>/": ("inbox:laptop_setup", "login", "get"),
    "inbox/laptop/bundle.zip": ("inbox:laptop_bundle", "public", "get"),
    "inbox/laptop/install.sh": ("inbox:laptop_install_sh", "public", "get"),
    "inbox/profile/": ("inbox:profile", "login", "get"),
    "inbox/edit/": ("inbox:edit", "login", "post"),
    "inbox/remove/<int:pk>/": ("inbox:remove_chat", "login", "post"),
    "inbox/streak/<int:pk>/": ("inbox:mark_streak", "login", "post"),
    "inbox/rename/<int:pk>/merge/": ("inbox:confirm_rename", "login", "post"),
    "inbox/rename/<int:pk>/dismiss/": ("inbox:dismiss_rename", "login", "post"),
    "inbox/change/<int:pk>/dismiss/": ("inbox:dismiss_change", "login", "post"),
    "inbox/notfound/<int:pk>/dismiss/": ("inbox:dismiss_not_found", "login", "post"),
    "inbox/import/": ("inbox:import", "login", "post"),
    "inbox/read-plan/": ("inbox:read_plan", "login", "get"),
    "inbox/sends/": ("inbox:record_sends", "login", "post"),
    "streaks/send-settings/": ("streaks:send_settings", "login", "post"),
    "streaks/send-list/<int:pk>/": ("streaks:send_list", "login", "get"),
    "streaks/chats/<int:pk>/pause/": ("streaks:toggle_pause", "login", "post"),
}

# Which of the victim's rows each <int:pk> route is aimed at.
PK_TARGET = {
    "inbox:account_switch": "account",
    "inbox:account_remove": "account",
    "streaks:send_list": "account",
    "inbox:remove_chat": "plain",
    "inbox:mark_streak": "streak",
    "inbox:confirm_rename": "renamed",
    "inbox:dismiss_rename": "renamed",
    "inbox:dismiss_change": "changed",
    "inbox:dismiss_not_found": "missing",
    "streaks:toggle_pause": "streak",
}

SCRIPT = "<script>alert(1)</script>"
IMG = '"><img src=x onerror=alert(2)>'
BREAKOUT = "</script><script>alert(3)</script>"


def url_for(name, pk=1):
    if name == "inbox:laptop_setup":
        return reverse(name, args=["mac"])
    if "<int:pk>" in next(r for r, v in ROUTES.items() if v[0] == name):
        return reverse(name, args=[pk])
    return reverse(name)


def make_victim(name, prefix):
    """An account with one chat for every state a <pk> route acts on."""
    account = make_account(name)
    seed(
        account,
        [
            chat(f"@{prefix}_streak", 5),
            chat(f"@{prefix}_plain"),
            chat(f"@{prefix}_old", 9),
            chat(f"@{prefix}_renamed"),
            chat(f"@{prefix}_changed"),
            chat(f"@{prefix}_missing", 3),
        ],
    )
    rows = {
        c.handle.removeprefix(f"@{prefix}_"): c for c in account.conversations.all()
    }
    rows["renamed"].rename_of = rows["old"]
    rows["renamed"].is_new = True
    rows["renamed"].save()
    rows["changed"].renamed_from = f"{prefix} before"
    rows["changed"].renamed_at = timezone.now()
    rows["changed"].save()
    rows["missing"].not_found_at = timezone.now()
    rows["missing"].save()
    Send.objects.create(
        conversation=rows["streak"], day=timezone.now().date(), status="sent"
    )
    schedule_for(account)
    pks = {key: row.pk for key, row in rows.items()}
    pks["account"] = account.pk
    return account, pks


def snapshot(**owner):
    """Every row the app stores, or only one account's with account=..."""
    account = owner.get("account")
    querysets = {
        "users": get_user_model().objects.all(),
        "accounts": TikTokAccount.objects.all(),
        "chats": Conversation.objects.all(),
        "schedules": Schedule.objects.all(),
        "sends": Send.objects.all(),
    }
    if account is not None:
        querysets = {
            "accounts": TikTokAccount.objects.filter(pk=account.pk),
            "chats": Conversation.objects.filter(account=account),
            "schedules": Schedule.objects.filter(account=account),
            "sends": Send.objects.filter(conversation__account=account),
        }
    return {key: list(qs.order_by("pk").values()) for key, qs in querysets.items()}


class Tags(HTMLParser):
    """The elements a browser would build from a page."""

    def __init__(self, html):
        super().__init__()
        self.tags = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


class RouteInventoryTests(TestCase):
    def test_every_route_is_classified(self):
        found = set()

        def walk(patterns, prefix):
            for entry in patterns:
                route = prefix + str(entry.pattern)
                if route == "admin/":
                    continue
                if isinstance(entry, URLPattern):
                    found.add(route)
                else:
                    walk(entry.url_patterns, route)

        walk(get_resolver().url_patterns, "")
        self.assertEqual(found, set(ROUTES))

    def test_every_pk_route_has_a_two_user_case(self):
        with_pk = {v[0] for r, v in ROUTES.items() if "<int:pk>" in r}
        self.assertEqual(with_pk, set(PK_TARGET))

    def test_no_view_is_exempt_from_csrf(self):
        for name, _access, _method in ROUTES.values():
            view = resolve(url_for(name)).func
            self.assertFalse(getattr(view, "csrf_exempt", False), name)


class AnonymousAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.victim, cls.pks = make_victim("ben", "ben")

    def test_private_routes_redirect_to_login_or_refuse_and_change_nothing(self):
        before = snapshot()
        data = {
            "picker": "1",
            "label": "x",
            "streak": "1",
            "kind": "emoji",
            "text": "x",
            "timezone": "UTC",
            f"streak-{self.pks['plain']}": "on",
        }
        for name, access, primary in ROUTES.values():
            if access != "login":
                continue
            url = url_for(name, self.pks.get(PK_TARGET.get(name), 1))
            for method in ("get", "post"):
                with self.subTest(route=name, method=method):
                    response = getattr(self.client, method)(
                        url, data if method == "post" else {}
                    )
                    if method == primary or response.status_code != 405:
                        self.assertEqual(response.status_code, 302)
                        self.assertTrue(response["Location"].startswith("/login/?"))
        self.assertEqual(snapshot(), before)

    def test_json_bodies_naming_an_account_are_refused(self):
        before = snapshot()
        body = {
            "account": self.victim.pk,
            "chats": [{"handle": "@evil", "name": "Evil", "preview": ""}],
            "sent": ["@ben_streak"],
            "missing": ["@ben_streak"],
        }
        for name in ("inbox:import", "inbox:record_sends"):
            response = self.client.post(
                reverse(name), body, content_type="application/json"
            )
            self.assertEqual(response.status_code, 302)
        response = self.client.get(
            reverse("inbox:read_plan"), {"account": self.victim.pk}
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(snapshot(), before)

    def test_public_routes_answer_without_private_data_or_changes(self):
        before = snapshot()
        for name, access, primary in ROUTES.values():
            if access != "public" or primary != "get" or name == "accounts:signup":
                continue
            with self.subTest(route=name):
                response = self.client.get(url_for(name))
                self.assertEqual(response.status_code, 200)
                self.assertNotIn(b"@ben_", response.content)
        self.assertEqual(snapshot(), before)

    def test_bundle_holds_no_database_or_environment_file(self):
        response = self.client.get(reverse("inbox:laptop_bundle"))
        names = zipfile.ZipFile(io.BytesIO(response.content)).namelist()
        self.assertTrue(names)
        for name in names:
            self.assertNotRegex(name, r"(\.env|\.sqlite3|session|cookies)")

    def test_logout_changes_nothing(self):
        before = snapshot()
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        self.assertEqual(self.client.post(reverse("logout")).status_code, 302)
        self.assertEqual(snapshot(), before)

    @override_settings(SIGNUP_OPEN=False)
    def test_closed_signup_creates_no_user(self):
        data = {"username": "eve", "password1": PASSWORD, "password2": PASSWORD}
        self.assertEqual(self.client.get("/signup/").status_code, 404)
        self.assertEqual(self.client.post("/signup/", data).status_code, 404)
        self.assertFalse(get_user_model().objects.filter(username="eve").exists())


class TwoUserTests(TestCase):
    """Ana (signed in) aims every request at Ben's rows."""

    @classmethod
    def setUpTestData(cls):
        cls.ana, cls.mine = make_victim("ana", "ana")
        cls.ben, cls.theirs = make_victim("ben", "ben")

    def setUp(self):
        self.client.force_login(self.ana.owner)
        self.before = snapshot(account=self.ben)

    def assertBenUnchanged(self):
        self.assertEqual(snapshot(account=self.ben), self.before)

    def post_json(self, name, body):
        return self.client.post(reverse(name), body, content_type="application/json")

    def request_pk(self, name, pk, **headers):
        primary = next(v[2] for v in ROUTES.values() if v[0] == name)
        url = url_for(name, pk)
        if primary == "get":
            return self.client.get(url, headers=headers)
        return self.client.post(url, {"streak": "0", "inline": "1"}, headers=headers)

    def test_another_users_pk_is_not_found_or_a_no_op(self):
        no_op = {"inbox:confirm_rename", "inbox:dismiss_rename"}
        for name, target in PK_TARGET.items():
            with self.subTest(route=name):
                response = self.request_pk(name, self.theirs[target])
                if name in no_op:  # documented: back to the list with a notice
                    self.assertRedirects(
                        response,
                        reverse("inbox:inbox"),
                        fetch_redirect_response=False,
                    )
                else:
                    self.assertEqual(response.status_code, 404)
                self.assertBenUnchanged()

    def test_htmx_switch_to_another_users_account_is_not_found(self):
        response = self.request_pk(
            "inbox:account_switch", self.ben.pk, HX_Request="true"
        )
        self.assertEqual(response.status_code, 404)
        self.assertNotEqual(self.client.session.get("tiktok_account"), self.ben.pk)

    def test_own_pk_works_so_the_refusals_above_are_meaningful(self):
        TikTokAccount.objects.create(owner=self.ana.owner, label="Second")
        order = [n for n in PK_TARGET if n != "inbox:account_remove"]
        order.remove("inbox:remove_chat")
        order += ["inbox:remove_chat"]
        for name in order:
            with self.subTest(route=name):
                pk = self.mine.get(PK_TARGET[name])
                if name == "inbox:dismiss_rename":  # merged by confirm_rename
                    pk = self.mine["plain"]
                    Conversation.objects.filter(pk=pk).update(
                        rename_of=self.mine["streak"]
                    )
                before = snapshot(account=self.ana)
                response = self.request_pk(name, pk)
                self.assertIn(response.status_code, (200, 302))
                if name not in ("inbox:account_switch", "streaks:send_list"):
                    self.assertNotEqual(snapshot(account=self.ana), before)
        self.assertBenUnchanged()

    def test_session_naming_another_users_account_falls_back_to_own(self):
        session = self.client.session
        session["tiktok_account"] = self.ben.pk
        session.save()
        for url in ("/", "/inbox/", "/inbox/?tab=all", "/inbox/tiktok/"):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, "@ana_")
                self.assertNotContains(response, "@ben_")
                self.assertNotContains(response, "Ben_")
        response = self.client.get("/inbox/profile/")
        self.assertNotContains(response, "@ben_")
        self.assertBenUnchanged()

    def test_import_naming_another_users_account_goes_to_own_account(self):
        item = {"handle": "@ben_streak", "name": "Overwrite", "preview": "x"}
        response = self.post_json(
            "inbox:import",
            {"account": self.ben.pk, "me": "@ana_new", "chats": [item]},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            self.ana.conversations.get(handle="@ben_streak").name, "Overwrite"
        )
        self.assertBenUnchanged()

    def test_sends_report_ignores_another_users_account_and_handles(self):
        handles = [f"@ben_{k}" for k in ("streak", "old", "missing", "plain")]
        sends = Send.objects.count()
        response = self.post_json(
            "inbox:record_sends",
            {
                "account": self.ben.pk,
                "sent": handles,
                "emoji": handles,
                "failed": handles,
                "missing": handles,
            },
        )
        self.assertEqual(
            response.json(), {"count": 0, "failed_names": [], "missing": []}
        )
        self.assertEqual(Send.objects.count(), sends)
        self.assertBenUnchanged()

    def test_shared_handle_is_logged_only_on_own_account(self):
        for account in (self.ana, self.ben):
            Conversation.objects.create(
                account=account,
                handle="@shared",
                name="S",
                streak_days=2,
                seen_at=timezone.now(),
            )
        self.before = snapshot(account=self.ben)
        response = self.post_json(
            "inbox:record_sends", {"account": self.ben.pk, "sent": ["@shared"]}
        )
        self.assertEqual(response.json()["count"], 1)
        self.assertEqual(self.ana.conversations.get(handle="@shared").streak_days, 3)
        self.assertBenUnchanged()

    def test_read_plan_naming_another_users_account_returns_own_plan(self):
        response = self.client.get(reverse("inbox:read_plan"), {"account": self.ben.pk})
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"@ana_streak", response.content)
        self.assertNotIn(b"@ben_", response.content)
        self.assertBenUnchanged()

    def test_streak_picker_ignores_another_users_chat_pks(self):
        data = {"picker": "1"}
        for key, pk in self.theirs.items():
            if key == "account":
                continue
            data |= {
                f"days-{pk}": "999",
                f"group-{pk}": "on",
                f"waiting-{pk}": "on",
            }
        data[f"streak-{self.theirs['plain']}"] = "on"
        response = self.client.post("/inbox/edit/", data)
        self.assertEqual(response.status_code, 302)
        self.assertBenUnchanged()

    def test_bad_days_for_another_users_chat_does_not_name_it(self):
        response = self.client.post(
            "/inbox/edit/", {f"days-{self.theirs['streak']}": "abc"}, follow=True
        )
        self.assertNotContains(response, "Ben_")
        self.assertBenUnchanged()

    def test_send_settings_naming_another_account_changes_only_own(self):
        data = {"account": self.ben.pk, "timezone": "Asia/Tokyo"}
        data |= {"kind": "emoji", "text": "zz"}
        self.client.post("/streaks/send-settings/", data)
        self.assertEqual(Schedule.objects.get(account=self.ana).text, "zz")
        self.assertBenUnchanged()


class CsrfTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ana, cls.mine = make_victim("ana", "ana")
        TikTokAccount.objects.create(owner=cls.ana.owner, label="Second")

    def test_every_post_without_a_token_is_refused_and_changes_nothing(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.ana.owner)
        before = snapshot()
        for name, _access, _method in ROUTES.values():
            with self.subTest(route=name):
                url = url_for(name, self.mine.get(PK_TARGET.get(name), 1))
                response = client.post(url, {"streak": "0", "label": "x"})
                self.assertEqual(response.status_code, 403)
        for name in ("inbox:import", "inbox:record_sends"):
            with self.subTest(route=name, body="json"):
                body = {"sent": ["@ana_streak"]}
                body["chats"] = [{"handle": "@evil", "name": "E", "preview": ""}]
                response = client.post(
                    reverse(name), body, content_type="application/json"
                )
                self.assertEqual(response.status_code, 403)
        self.assertEqual(snapshot(), before)
        self.assertIn("_auth_user_id", client.session)

    def test_the_same_post_with_a_token_is_accepted(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.ana.owner)
        client.get("/inbox/")
        token = client.cookies["csrftoken"].value
        response = client.post(
            url_for("streaks:toggle_pause", self.mine["streak"]),
            {"csrfmiddlewaretoken": token},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Conversation.objects.get(pk=self.mine["streak"]).send_paused)

    def test_admin_posts_without_a_token_are_refused(self):
        boss = get_user_model().objects.create_superuser("boss", password=PASSWORD)
        client = Client(enforce_csrf_checks=True)
        client.force_login(boss)
        before = snapshot()
        pk = self.mine["streak"]
        for url, data in (
            ("/admin/login/", {"username": "boss", "password": PASSWORD}),
            ("/admin/logout/", {}),
            (f"/admin/inbox/conversation/{pk}/delete/", {"post": "yes"}),
            (
                "/admin/inbox/conversation/",
                {"action": "delete_selected", "_selected_action": pk, "post": "yes"},
            ),
        ):
            with self.subTest(url=url):
                self.assertEqual(client.post(url, data).status_code, 403)
        self.assertEqual(snapshot(), before)


class AdminAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ana = make_user("ana")
        cls.ben, cls.pks = make_victim("ben", "ben")

    def admin_urls(self):
        urls = ["/admin/", "/admin/password_change/"]
        for model in admin.site._registry:
            base = f"/admin/{model._meta.app_label}/{model._meta.model_name}/"
            row = model._default_manager.first()
            pk = row.pk if row else 1
            urls += [base, f"{base}add/"]
            urls += [f"{base}{pk}/{view}/" for view in ("change", "delete", "history")]
        return urls

    def test_non_staff_user_is_sent_to_the_admin_login_everywhere(self):
        self.client.force_login(self.ana)
        before = snapshot()
        for url in self.admin_urls():
            for method in ("get", "post"):
                with self.subTest(url=url, method=method):
                    response = getattr(self.client, method)(url, {"post": "yes"})
                    self.assertEqual(response.status_code, 302)
                    self.assertTrue(response["Location"].startswith("/admin/login/"))
        self.assertEqual(snapshot(), before)

    def test_anonymous_is_sent_to_the_admin_login(self):
        for url in self.admin_urls():
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response["Location"].startswith("/admin/login/"))

    def test_non_staff_cannot_log_in_through_the_admin_form(self):
        response = self.client.post(
            "/admin/login/", {"username": "ana", "password": PASSWORD}
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)


class HostileTextTests(TestCase):
    def setUp(self):
        self.account = make_account("ana")
        self.client.force_login(self.account.owner)

    def assertInert(self, response):
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        for payload in (SCRIPT, IMG, BREAKOUT):
            self.assertNotIn(payload, html)
        for tag, attrs in Tags(html).tags:
            self.assertEqual([a for a in attrs if a.startswith("on")], [], tag)
            if tag == "script":
                self.assertTrue(
                    attrs.get("src") or attrs.get("type") == "application/json",
                    attrs,
                )
        return html

    def import_chats(self, items):
        return self.client.post(
            "/inbox/import/", {"chats": items}, content_type="application/json"
        )

    def test_hostile_names_and_previews_are_stored_and_rendered_escaped(self):
        items = [
            {"handle": f"@h{i}", "name": name, "preview": name}
            for i, name in enumerate((SCRIPT, IMG, BREAKOUT))
        ]
        items[0]["avatar"] = f"https://p16.tiktokcdn.com/a{IMG}"
        items.append({"handle": BREAKOUT, "name": "plain", "preview": IMG})
        self.assertEqual(self.import_chats(items).status_code, 200)
        rows = {c.handle: c for c in self.account.conversations.all()}
        self.assertEqual(rows["@h0"].name, SCRIPT)
        self.assertEqual(rows["@h1"].preview, IMG)
        self.assertIn(BREAKOUT, rows)

        # Every dashboard notice and list state, each showing a hostile name.
        now = timezone.now()
        Conversation.objects.filter(account=self.account).update(streak_days=2)
        rows["@h1"].refresh_from_db()
        Conversation.objects.filter(pk=rows["@h1"].pk).update(
            renamed_from=SCRIPT, renamed_at=now, not_found_at=now, is_new=True
        )
        old = Conversation.objects.create(
            account=self.account, handle="@old", name=IMG, seen_at=now
        )
        Conversation.objects.filter(pk=rows["@h2"].pk).update(rename_of=old)
        Conversation.objects.filter(pk=rows["@h0"].pk).update(is_new=True)

        for url in ("/", "/inbox/", "/inbox/?tab=all", "/inbox/tiktok/"):
            with self.subTest(url=url):
                html = self.assertInert(self.client.get(url))
                if url != "/inbox/tiktok/":
                    self.assertIn(escape(SCRIPT), html)
                    self.assertIn(escape(IMG), html)
        self.assertInert(self.client.get("/inbox/profile/"))

    def test_hostile_name_in_a_message_is_escaped(self):
        seed(self.account, [chat("@x", 1, name=SCRIPT)])
        pk = self.account.conversations.get().pk
        response = self.client.post(f"/streaks/chats/{pk}/pause/", follow=True)
        self.assertIn(escape(SCRIPT), self.assertInert(response))

    def test_hostile_account_label_is_escaped(self):
        for label in (SCRIPT, IMG, BREAKOUT):
            self.client.post("/inbox/accounts/add/", {"label": label})
        for url in ("/", "/inbox/", "/inbox/tiktok/", "/inbox/profile/"):
            with self.subTest(url=url):
                self.assertInert(self.client.get(url))


class InjectionTests(TestCase):
    STRINGS = (
        "'; DROP TABLE inbox_conversation; --",
        "x' OR '1'='1",
        'a" OR ""="',
        "1) UNION SELECT password FROM accounts_user --",
    )

    def setUp(self):
        self.ana = make_account("ana")
        self.ben, _ = make_victim("ben", "ben")
        self.client.force_login(self.ana.owner)
        self.before = snapshot(account=self.ben)

    def post_json(self, url, body):
        return self.client.post(url, body, content_type="application/json")

    def test_handles_and_names_are_stored_literally(self):
        items = [{"handle": s, "name": s, "preview": s} for s in self.STRINGS]
        self.assertEqual(
            self.post_json("/inbox/import/", {"chats": items}).status_code, 200
        )
        stored = set(self.ana.conversations.values_list("handle", "name", "preview"))
        self.assertEqual(stored, {(s, s, s) for s in self.STRINGS})
        self.assertEqual(snapshot(account=self.ben), self.before)

    def test_sends_report_matches_only_the_exact_handle(self):
        response = self.post_json(
            "/inbox/sends/",
            {"sent": list(self.STRINGS), "missing": list(self.STRINGS)},
        )
        self.assertEqual(response.json()["count"], 0)
        self.assertEqual(snapshot(account=self.ben), self.before)

    def test_query_string_label_and_login_injection_change_nothing_else(self):
        for s in self.STRINGS:
            response = self.client.get("/inbox/read-plan/", {"account": s})
            self.assertEqual(response.status_code, 200)
            self.assertNotIn(b"@ben_", response.content)
        self.client.post("/inbox/accounts/add/", {"label": self.STRINGS[0]})
        self.assertTrue(TikTokAccount.objects.filter(label=self.STRINGS[0]).exists())
        other = Client()
        other.post("/login/", {"username": self.STRINGS[1], "password": "x"})
        self.assertNotIn("_auth_user_id", other.session)
        self.assertEqual(snapshot(account=self.ben), self.before)


class MalformedInputTests(TestCase):
    URLS = ("/inbox/import/", "/inbox/sends/")

    def setUp(self):
        self.account = make_account("ana")
        seed(self.account, [chat("@mia", 2)])
        schedule_for(self.account)  # made on first use; not a change to look for
        self.client.force_login(self.account.owner)
        self.client.raise_request_exception = False

    def post_raw(self, url, body):
        return self.client.post(url, body, content_type="application/json")

    def assertRefused(self, url, bodies):
        before = snapshot()
        for body in bodies:
            with self.subTest(url=url, body=body[:60]):
                self.assertEqual(self.post_raw(url, body).status_code, 400)
        self.assertEqual(snapshot(), before)

    def test_wrong_top_level_types_and_broken_json_give_400(self):
        bodies = ["", "null", "[]", '"x"', "1", "true", "{", "\x00", "1" * 5000]
        for url in self.URLS:
            self.assertRefused(url, bodies)

    def test_import_wrong_field_types_give_400(self):
        ok = {"handle": "@z", "name": "Z", "preview": ""}
        bad = [1, "x", {}, None, []]
        bad += [[1], [None], [[]]]
        bad += [[ok | {key: value}] for key in ok for value in (1, None, [], {})]
        bodies = [json.dumps({"chats": value}) for value in bad]
        bodies += [json.dumps({"chats": [ok], "partial": v}) for v in (1, "yes", None)]
        self.assertRefused("/inbox/import/", bodies)

    def test_import_wrong_optional_types_are_ignored(self):
        item = {"handle": "@z", "name": "Z", "preview": "", "avatar": {}, "uid": []}
        for value in (1.5, "x", [], {}, True, None):
            body = {"account": value, "compare_at": value, "me": value}
            body["chats"] = [item]
            with self.subTest(value=value):
                response = self.post_raw("/inbox/import/", json.dumps(body))
                self.assertEqual(response.status_code, 200)

    def test_sends_wrong_field_types_give_400(self):
        bodies = [
            json.dumps({key: value})
            for key in ("sent", "emoji", "failed", "missing")
            for value in (1, "x", {}, None, [1], [None], [[]])
        ]
        self.assertRefused("/inbox/sends/", bodies)

    def test_huge_ids_do_not_cause_a_server_error(self):
        big = 10**30
        for name, target in PK_TARGET.items():
            with self.subTest(route=name):
                url = url_for(name, big)
                method = self.client.get if target == "account" else self.client.post
                if name in ("inbox:account_switch", "inbox:account_remove"):
                    method = self.client.post
                self.assertLess(method(url).status_code, 500)
        for url in self.URLS:
            body = json.dumps({"account": big})
            self.assertLess(self.post_raw(url, body).status_code, 500)

    def test_import_lone_surrogate_is_refused_and_stores_nothing(self):
        item = {"handle": "@z", "name": "\ud800", "preview": ""}
        self.assertRefused("/inbox/import/", [json.dumps({"chats": [item]})])

    # The tests below fail at the time of writing: the server answers 500.

    def test_import_deeply_nested_json_gives_400(self):
        self.assertRefused("/inbox/import/", ["[" * 200_000])

    def test_sends_deeply_nested_json_gives_400(self):
        self.assertRefused("/inbox/sends/", ["[" * 200_000])

    def test_sends_lone_surrogate_in_sent_gives_400(self):
        self.assertRefused("/inbox/sends/", [json.dumps({"sent": ["\ud800"]})])

    def test_sends_lone_surrogate_in_missing_saves_nothing(self):
        body = json.dumps({"sent": ["@mia"], "missing": ["\ud800"]})
        self.assertRefused("/inbox/sends/", [body])

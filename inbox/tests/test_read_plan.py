from django.test import TestCase
from django.urls import reverse

from inbox import services
from inbox.models import Conversation
from inbox.tests.helpers import PASSWORD, chat, make_account, seed


class ReadPlanTests(TestCase):
    def setUp(self):
        self.account = make_account("ana")
        self.client.login(username="ana", password=PASSWORD)
        self.url = reverse("inbox:read_plan")

    def plan(self, query=""):
        response = self.client.get(self.url + query)
        self.assertEqual(response.status_code, 200)
        return response.json()["plan"]

    def test_the_plan_lists_the_top_fifty_in_stored_order(self):
        seed(self.account, [chat(f"@user{i}") for i in range(60)])
        Conversation.objects.filter(handle="@user3").update(removed=True)
        plan = self.plan()
        stored = list(
            self.account.conversations.filter(removed=False)
            .order_by("position", "pk")
            .values_list("handle", flat=True)[:50]
        )
        self.assertEqual([c["handle"] for c in plan["top"]], stored)
        self.assertEqual(len(plan["top"]), 50)
        self.assertNotIn("@user3", stored)
        first = self.account.conversations.get(handle=stored[0])
        self.assertEqual(
            plan["top"][0],
            {"handle": first.handle, "name": first.name, "preview": first.preview},
        )

    def test_the_plan_lists_every_streak_handle(self):
        seed(
            self.account,
            [chat("@a", 3)] + [chat(f"@n{i}") for i in range(55)] + [chat("@z", 9)],
        )
        Conversation.objects.filter(handle="@z").update(position=900)
        plan = self.plan()
        self.assertEqual(sorted(plan["streaks"]), ["@a", "@z"])
        self.assertNotIn("@z", [c["handle"] for c in plan["top"]])

    def test_the_plan_is_null_with_more_than_200_streak_chats(self):
        seed(self.account, [chat(f"@s{i}", 2) for i in range(201)])
        self.assertIsNone(self.plan())
        Conversation.objects.filter(handle="@s0").update(streak_days=0)
        self.assertEqual(len(self.plan()["streaks"]), services.QUICK_STREAKS)

    def test_the_plan_is_null_before_the_first_read(self):
        unlinked = make_account("bo", connected=False)
        self.assertIsNone(services.quick_read_plan(unlinked))
        self.client.logout()
        self.client.login(username="bo", password=PASSWORD)
        self.assertIsNone(self.plan())
        # Linked but with no visible chat.
        self.account.conversations.all().delete()
        self.client.logout()
        self.client.login(username="ana", password=PASSWORD)
        self.assertIsNone(self.plan())

    def test_the_plan_never_shows_another_owners_chats(self):
        seed(self.account, [chat("@mine", 4)])
        other = make_account("cy")
        seed(other, [chat("@theirs", 8)])
        for query in (f"?account={other.pk}", "?account=abc", "?account=-1"):
            plan = self.plan(query)
            self.assertEqual([c["handle"] for c in plan["top"]], ["@mine"], query)
            self.assertEqual(plan["streaks"], ["@mine"])

    def test_the_plan_ignores_an_absurdly_long_account_number(self):
        seed(self.account, [chat("@mine", 4)])
        plan = self.plan("?account=" + "1" * 5000)
        self.assertEqual([c["handle"] for c in plan["top"]], ["@mine"])

    def test_the_plan_needs_login_and_get(self):
        self.assertEqual(self.client.post(self.url).status_code, 405)
        self.assertIn("no-cache", self.client.get(self.url)["Cache-Control"])
        self.client.logout()
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login/", response["Location"])

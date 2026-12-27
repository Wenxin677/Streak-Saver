"""The dashboard's "Same person?" and "New chats" answers, saved in the
background (assets/js/answers.js)."""

from django.conf import settings
from django.contrib.messages import get_messages
from django.test import TestCase
from django.urls import reverse

from inbox import services
from inbox.models import TikTokAccount
from inbox.tests.helpers import chat, make_account, seed

BACKGROUND = {"X-Background": "1"}


class BackgroundAnswerTests(TestCase):
    def setUp(self):
        self.account = make_account()
        seed(self.account, [chat("@old", 3)])
        seed(self.account, [chat("@new"), chat("@sam")])
        self.account.conversations.filter(handle="@old").update(streak_days=3)
        self.old = self.account.conversations.get(handle="@old")
        self.new = self.account.conversations.get(handle="@new")
        self.new.rename_of = self.old
        self.new.save()
        self.sam = self.account.conversations.get(handle="@sam")
        self.client.force_login(self.account.owner)

    def post(self, name, pk, data=None, headers=BACKGROUND):
        return self.client.post(
            reverse(f"inbox:{name}", args=[pk]),
            {"back": "home", **(data or {})},
            headers=headers,
        )

    def test_mark_streak_answers_204_and_saves(self):
        response = self.post("mark_streak", self.sam.pk, {"streak": "1"})
        self.assertEqual(response.status_code, 204)
        self.sam.refresh_from_db()
        self.assertEqual((self.sam.streak_days, self.sam.is_new), (1, False))

    def assert_saved_quietly(self, response):
        self.assertEqual(response.status_code, 204)
        self.assertEqual(list(get_messages(response.wsgi_request)), [])

    def test_confirming_a_rename_answers_204_and_merges(self):
        self.assert_saved_quietly(self.post("confirm_rename", self.new.pk))
        self.assertEqual(self.account.conversations.get(handle="@new").streak_days, 3)

    def test_dismissing_a_rename_answers_204_and_clears_it(self):
        self.assert_saved_quietly(self.post("dismiss_rename", self.new.pk))
        self.new.refresh_from_db()
        self.assertIsNone(self.new.rename_of)

    def test_a_stale_suggestion_answers_409(self):
        for name in ("confirm_rename", "dismiss_rename"):
            with self.subTest(name):
                self.assertEqual(self.post(name, self.sam.pk).status_code, 409)

    def test_a_missing_chat_answers_404(self):
        self.assertEqual(self.post("mark_streak", 999999).status_code, 404)

    def test_signed_out_answers_a_redirect_not_204(self):
        self.client.logout()
        self.assertEqual(self.post("mark_streak", self.sam.pk).status_code, 302)

    def test_without_the_header_the_form_still_redirects(self):
        for name, pk in (("mark_streak", self.sam.pk), ("dismiss_rename", self.new.pk)):
            with self.subTest(name):
                response = self.post(name, pk, headers={})
                self.assertRedirects(response, reverse("home"))

    def test_the_answer_goes_to_the_account_of_the_card(self):
        other = TikTokAccount.objects.create(
            owner=self.account.owner, label="Two", profile="two"
        )
        session = self.client.session
        session[services.SESSION_KEY] = other.pk
        session.save()
        response = self.post(
            "mark_streak", self.sam.pk, {"streak": "1", "account": self.account.pk}
        )
        self.assertEqual(response.status_code, 204)
        self.sam.refresh_from_db()
        self.assertEqual(self.sam.streak_days, 1)

    def test_another_owners_account_is_not_accepted(self):
        stranger = make_account("bo")
        seed(stranger, [chat("@zed")])
        zed = stranger.conversations.get()
        response = self.post(
            "mark_streak", zed.pk, {"streak": "1", "account": stranger.pk}
        )
        self.assertEqual(response.status_code, 404)

    def test_a_background_answer_does_not_write_the_session(self):
        response = self.post("mark_streak", self.sam.pk, {"streak": "0"})
        self.assertNotIn(settings.SESSION_COOKIE_NAME, response.cookies)

    def test_the_dashboard_marks_the_cards(self):
        page = self.client.get(reverse("home"))
        self.assertContains(page, f'data-answer="{self.new.pk}"')
        self.assertContains(page, f'data-answer="{self.sam.pk}"')
        self.assertContains(page, "data-answer-form", count=4)

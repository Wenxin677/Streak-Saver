"""The All chats Save and the "Chat not found" Dismiss, saved in the background
(assets/js/busy.js and answers.js)."""

from django.conf import settings
from django.contrib.messages import get_messages
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from inbox.tests.helpers import chat, make_account, seed

BACKGROUND = {"X-Background": "1"}


class BackgroundSaveTests(TestCase):
    def setUp(self):
        self.account = make_account()
        seed(self.account, [chat("@mia"), chat("@sam")])
        self.mia = self.account.conversations.get(handle="@mia")
        self.client.force_login(self.account.owner)

    def save(self, data=None, headers=BACKGROUND):
        return self.client.post(
            reverse("inbox:edit"),
            {"picker": "1", "account": self.account.pk, **(data or {})},
            headers=headers,
        )

    def dismiss(self, pk, headers=BACKGROUND):
        return self.client.post(
            reverse("inbox:dismiss_not_found", args=[pk]),
            {"back": "home", "account": self.account.pk},
            headers=headers,
        )

    def assert_saved_quietly(self, response):
        self.assertEqual(response.status_code, 204)
        self.assertEqual(list(get_messages(response.wsgi_request)), [])
        self.assertNotIn(settings.SESSION_COOKIE_NAME, response.cookies)

    def test_the_picker_answers_204_and_saves(self):
        self.assert_saved_quietly(self.save({f"streak-{self.mia.pk}": "on"}))
        self.mia.refresh_from_db()
        self.assertGreater(self.mia.streak_days, 0)

    def test_a_refused_save_answers_400_with_the_reason(self):
        response = self.save({f"days-{self.mia.pk}": "lots"})
        self.assertEqual(response.status_code, 400)
        self.assertTrue(response.json()["error"])
        self.assertEqual(list(get_messages(response.wsgi_request)), [])

    def test_the_picker_without_the_header_still_redirects(self):
        response = self.save(headers={})
        self.assertRedirects(response, reverse("inbox:inbox") + "?tab=all")

    def test_dismissing_not_found_answers_204_and_clears_it(self):
        self.mia.not_found_at = timezone.now()
        self.mia.save()
        self.assert_saved_quietly(self.dismiss(self.mia.pk))
        self.mia.refresh_from_db()
        self.assertIsNone(self.mia.not_found_at)

    def test_a_notice_that_is_gone_answers_409(self):
        self.assertEqual(self.dismiss(999999).status_code, 409)
        self.assertEqual(self.dismiss(999999, headers={}).status_code, 404)

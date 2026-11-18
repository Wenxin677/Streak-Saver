from django.test import TestCase, override_settings
from django.urls import reverse

from accounts import throttle
from inbox.tests.helpers import PASSWORD, make_user

NEW = {
    "username": "owner",
    "password1": "a much longer passphrase 77",
    "password2": "a much longer passphrase 77",
}


class SignupTests(TestCase):
    def test_first_account_can_sign_up_and_is_logged_in(self):
        response = self.client.post(reverse("accounts:signup"), NEW)
        self.assertRedirects(response, reverse("home"), fetch_redirect_response=False)
        self.assertIn("_auth_user_id", self.client.session)

    def test_signup_closes_after_the_first_account(self):
        make_user("owner")
        self.assertEqual(self.client.get(reverse("accounts:signup")).status_code, 404)
        self.assertNotContains(self.client.get(reverse("login")), "Sign up")

    @override_settings(SIGNUP_OPEN=True)
    def test_signup_can_be_opened(self):
        make_user("owner")
        self.assertEqual(self.client.get(reverse("accounts:signup")).status_code, 200)


class LoginTests(TestCase):
    def test_login_works(self):
        make_user("ana")
        response = self.client.post(
            reverse("login"), {"username": "ana", "password": PASSWORD}
        )
        self.assertRedirects(response, reverse("home"), fetch_redirect_response=False)

    def test_sign_in_page_shows_nyro_in_the_living_room(self):
        body = self.client.get(reverse("login")).content.decode()
        self.assertIn('data-room="login"', body)
        self.assertIn('data-heat="1"', body)
        # Nothing here may put Nyro to bed or remember a level.
        for attribute in ("data-locked", "data-level", "style="):
            self.assertNotIn(attribute, body)

    def test_username_is_locked_after_repeated_failures(self):
        make_user("ana")
        for _ in range(throttle.MAX_FAILURES):
            self.client.post(reverse("login"), {"username": "ana", "password": "wrong"})
        response = self.client.post(
            reverse("login"), {"username": "ana", "password": PASSWORD}
        )
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertContains(response, "Too many failed attempts")

    def test_pages_are_not_cached_when_signed_in(self):
        make_user("ana")
        self.client.login(username="ana", password=PASSWORD)
        self.assertIn("no-store", self.client.get(reverse("home"))["Cache-Control"])

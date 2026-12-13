"""Settings page: help and error text are tied to their controls."""

import re

from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from inbox.tests.helpers import PASSWORD, make_account
from streaks.forms import SendSettingsForm


class SendSettingsFormA11yTests(SimpleTestCase):
    def test_a_bad_value_marks_the_control_invalid_and_points_at_the_error(self):
        form = SendSettingsForm(
            {"timezone": "Nowhere/Land", "kind": "emoji", "text": "x"}
        )
        html = str(form["timezone"])
        self.assertIn('aria-invalid="true"', html)
        self.assertIn('aria-describedby="id_timezone-help id_timezone-error"', html)

    def test_a_fresh_form_points_only_at_the_help_text(self):
        html = str(SendSettingsForm()["timezone"])
        self.assertIn('aria-describedby="id_timezone-help"', html)
        self.assertNotIn("aria-invalid", html)


class SettingsPageA11yTests(TestCase):
    def test_the_page_has_the_help_ids_the_controls_point_at(self):
        make_account("ana")
        self.client.login(username="ana", password=PASSWORD)
        body = self.client.get(reverse("inbox:connection")).content.decode()
        self.assertIn('id="id_timezone-help"', body)
        self.assertIn('aria-describedby="id_timezone-help"', body)
        self.assertIn('<ol class="set-steps" role="list">', body)

    def test_power_mode_is_a_labelled_radio_group(self):
        make_account("ana")
        self.client.login(username="ana", password=PASSWORD)
        body = self.client.get(reverse("inbox:connection")).content.decode()
        self.assertIn('<legend class="set-strong">Power use</legend>', body)
        for key, text in (
            ("auto", "Automatic (less on battery)"),
            ("full", "Always full"),
            ("min", "Always save battery"),
        ):
            self.assertIn(f'name="power-mode" id="power-{key}" value="{key}"', body)
            self.assertRegex(
                body, rf'for="power-{key}">[^\n]*?{re.escape(text)}</label>'
            )
        self.assertEqual(body.count('name="power-mode"'), 3)
        self.assertRegex(body, r'id="power-auto" value="auto" checked')

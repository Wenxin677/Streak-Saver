"""The all-accounts controls: labelled, keyboard-reachable, 44 px targets, and
absent when there is only one account."""

import re
from pathlib import Path

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from inbox.models import TikTokAccount
from inbox.tests.helpers import PASSWORD, make_account

CSS = (Path(__file__).resolve().parents[2] / "assets/css/app.css").read_text()


def rule(selector):
    """The declarations of the CSS rule whose selector list contains `selector`."""
    for found in re.finditer(r"([^{}]+)\{([^{}]*)\}", CSS):
        if selector in [s.strip() for s in found.group(1).split(",")]:
            return found.group(2)
    return ""


def second_account(first, label="Second", linked=True):
    return TikTokAccount.objects.create(
        owner=first.owner,
        label=label,
        profile="abc123",
        connected_at=timezone.now() if linked else None,
    )


class AccountControlsTests(TestCase):
    def setUp(self):
        self.first = make_account("ana")
        self.client.login(username="ana", password=PASSWORD)

    def dashboard(self):
        return self.client.get(reverse("home")).content.decode()

    def streaks(self):
        return self.client.get(reverse("inbox:inbox")).content.decode()

    def test_account_rows_and_checkboxes_have_labels_and_44px_targets(self):
        other = second_account(self.first)
        body = self.dashboard()
        self.assertIn("<legend>Send all to</legend>", body)
        boxes = re.findall(r'<input type="checkbox" id="(run-pick-\d+)"', body)
        self.assertEqual(len(boxes), 2)
        for box_id in boxes:
            self.assertRegex(body, rf'<label for="{box_id}">[^<]+</label>')
        # The other account is a labelled switch button; the one in use is not.
        self.assertIn(f'aria-label="Use {other.label}"', body)
        self.assertNotIn(f'aria-label="Use {self.first.label}"', body)
        self.assertRegex(body, r'class="acct-main" aria-current="true"')
        self.assertEqual(body.count('aria-current="true"'), 1)
        self.assertIn(f'data-account-row="{self.first.pk}"', body)
        self.assertIn(f'data-account-row="{other.pk}"', body)
        self.assertIn('aria-label="Add account"', body)
        self.assertIn("data-run-all-live", body)
        self.assertNotRegex(body, r'role="(tab|tablist|tabpanel)"')
        # The Streaks page: the same switch buttons, no tab roles.
        page = self.streaks()
        self.assertIn('<nav class="seg tall acct-seg" aria-label="Accounts">', page)
        self.assertIn(f'aria-label="Use {other.label}"', page)
        self.assertEqual(page.count('aria-current="true"'), 1)
        self.assertNotRegex(page, r'role="(tab|tablist|tabpanel)"')
        # The stylesheet gives every new control at least 44 by 44 px.
        self.assertIn("min-height: 44px", rule(".run-pick-item label"))
        self.assertIn("min-width: 44px", rule(".run-pick-item label"))
        self.assertRegex(rule(".run-pick-item input"), r"width: 100%; height: 100%")
        self.assertIn("min-height: 56px", rule(".acct-main"))
        self.assertIn("min-width: 44px", rule(".acct-main"))
        self.assertIn("height: 44px", rule(".acct-seg-item"))
        self.assertIn("min-width: 44px", rule(".acct-seg-item"))
        self.assertIn("min-height: 44px", rule(".run-all-btns .btn"))
        self.assertIn("min-height: 44px", rule(".acct-add .btn"))
        self.assertIn("prefers-reduced-motion", CSS[CSS.index(".btn.is-filling") :])

    def test_two_accounts_with_one_linked_still_offer_one_pick_only(self):
        second_account(self.first, linked=False)
        body = self.dashboard()
        # The Accounts box is drawn; the list controls need two linked accounts
        # (the page hides them when fewer than two checkboxes are drawn).
        self.assertIn("data-accounts-box", body)
        self.assertEqual(body.count("data-run-all-pick"), 1)
        self.assertIn("Not connected", body)

    def test_with_one_account_none_of_the_new_controls_render(self):
        for page in (self.dashboard(), self.streaks()):
            for hook in (
                "data-accounts-box",
                "data-account-row",
                "data-account-ring",
                "data-run-all",
                "data-send-all-accounts",
                "data-read-all-accounts",
                "data-run-all-resume",
                "data-run-all-live",
                'aria-label="Accounts"',
                "Send all to",
            ):
                self.assertNotIn(hook, page)

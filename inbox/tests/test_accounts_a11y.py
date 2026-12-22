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
CODE = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)  # the rules, without their comments


def rule(selector):
    """The declarations of the CSS rule whose selector list contains `selector`."""
    for found in re.finditer(r"([^{}]+)\{([^{}]*)\}", CODE):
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
        self.assertIn("<legend>Send to</legend>", body)
        boxes = re.findall(r'<input type="checkbox" id="(run-pick-\d+)"', body)
        self.assertEqual(len(boxes), 2)
        for box_id in boxes:
            self.assertRegex(body, rf'<label for="{box_id}">[^<]+</label>')
        # The other account is a labelled switch button; the one in use is not.
        self.assertIn(f'aria-label="Use {other.label}"', body)
        self.assertNotIn(f'aria-label="Use {self.first.label}"', body)
        # The row in use is a plain element that can be given focus by script (A switch
        # moves focus to it) but is not in the tab order; "In use" stays in text.
        self.assertRegex(body, r'class="acct-main" aria-current="true" tabindex="-1"')
        self.assertIn("In use", body)
        self.assertEqual(body.count('aria-current="true"'), 1)
        self.assertIn(f'data-account-row="{self.first.pk}"', body)
        self.assertIn(f'data-account-row="{other.pk}"', body)
        self.assertIn('aria-label="Add account"', body)
        self.assertNotRegex(body, r'role="(tab|tablist|tabpanel)"')
        # The Streaks page: the same switch buttons, no tab roles.
        page = self.streaks()
        self.assertIn(
            '<nav class="seg tall acct-seg" aria-label="Accounts" data-switch-group>',
            page,
        )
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
        # .seg gives its own buttons 34 px; the account tabs override that to 44 px.
        self.assertIn("height: 44px", rule(".seg .acct-seg-item"))
        self.assertIn("line-height: normal", rule(".seg .acct-seg-item"))

    def test_one_polite_live_region_sits_in_the_page_frame_outside_main(self):
        second_account(self.first)
        for body in (self.dashboard(), self.streaks()):
            self.assertEqual(body.count("data-run-all-live"), 1)
            self.assertLess(body.index("data-run-all-live"), body.index('id="main"'))
            self.assertRegex(
                body, r'<p class="sr-only" aria-live="polite"[^>]*data-run-all-live'
            )
            # The list's addresses are in the frame too: any page can go on with a list.
            self.assertRegex(
                body, r'id="autoread"[^>]*data-send-list="/streaks/send-list/0/"'
            )
            self.assertRegex(body, r'id="autoread"[^>]*data-sends="/inbox/sends/"')

    def test_resume_is_the_main_button_and_a_sign_in_link_is_ready(self):
        second_account(self.first)
        body = self.dashboard()
        self.assertRegex(
            body, r'<button type="button" class="btn lg" data-run-all-resume hidden>'
        )
        self.assertRegex(
            body, r'<a href="/inbox/tiktok/"[^>]*data-run-all-signin hidden>Sign in</a>'
        )
        # Read all reads every account: the hint says so, the fieldset has it.
        self.assertIn("Read all reads every account, ticked or not.", body)
        self.assertIn('aria-describedby="run-all-help"', body)

    def test_long_account_names_have_a_title_for_the_cut_text(self):
        long = second_account(self.first, label="a" * 40)
        for body in (self.dashboard(), self.streaks()):
            self.assertIn(f'title="{long.label}"', body)

    def test_css_keeps_progress_readable_and_works_in_forced_colors(self):
        self.assertRegex(rule(".btn.is-filling:disabled"), r"opacity: 1")
        self.assertIn("--ink-3", rule(".run-pick-item label::before"))
        self.assertNotIn("--line-strong", rule(".run-pick-item label::before"))
        forced = CSS[CSS.index("@media (forced-colors: active)") :]
        self.assertIn(
            ".run-pick-item label::before { outline: 1px solid CanvasText", forced
        )
        self.assertIn(".acct-row.in-use .acct-main", forced)
        self.assertIn('.acct-seg-item[aria-current="true"]', forced)

    def test_the_idle_ring_is_hidden_and_the_box_has_no_card(self):
        self.assertIn("display: none", rule(".acct-ring"))
        self.assertIn("display: block", rule(".acct-ring.is-on"))
        self.assertIn("--ok", rule(".acct-ring.is-done .acct-ring-bar"))
        self.assertNotIn("background", rule(".accounts-box"))
        self.assertNotIn("padding", rule(".accounts-box"))
        self.assertNotIn("uppercase", rule(".acct-use"))

    def test_the_account_tabs_do_not_wrap_and_the_buttons_can_shrink(self):
        self.assertNotIn("wrap", rule(".acct-seg"))
        self.assertIn("max-width: 16ch", rule(".acct-seg-text"))
        self.assertIn("text-overflow: ellipsis", rule(".acct-seg-text"))
        self.assertIn("text-overflow: ellipsis", rule(".acct-label"))
        self.assertNotIn("overflow-wrap", rule(".acct-label"))
        self.assertIn("text-overflow: ellipsis", rule(".run-pick-item label"))
        # .pet-cta may shrink and wrap inside its card instead of overflowing it.
        cta = rule(".pet-cta")
        self.assertIn("min-width: 0", cta)
        self.assertNotIn("flex: none", cta)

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
                "data-run-all>",
                "data-send-all-accounts",
                "data-read-all-accounts",
                "data-run-all-resume",
                'aria-label="Accounts"',
                "<legend>Send to</legend>",
            ):
                self.assertNotIn(hook, page)
            # The page frame's live region is not a control: it is always there, once.
            self.assertEqual(page.count("data-run-all-live"), 1)
